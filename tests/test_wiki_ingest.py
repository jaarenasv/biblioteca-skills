from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import wiki_ingest

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "skills" / "llm-wiki" / "scripts" / "wiki_ingest.py"
FECHA = "2026-12-02"
INDICE = """# Índice: prueba

> 0 fuentes · 0 entidades · 0 conceptos · actualizado 2026-01-01

## Síntesis
- [[synthesis]]: estado actual del wiki

## Fuentes
| Fuente | Resumen | Ingerida |
| --- | --- | --- |

## Entidades

## Conceptos
"""


def _pagina(wiki: Path, rel: str, texto: str | bytes) -> Path:
    p = wiki / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(texto, bytes):
        p.write_bytes(texto)
    else:
        p.write_text(texto, encoding="utf-8", newline="\n")
    return p


def _wiki(tmp: Path) -> Path:
    wiki = tmp / "wiki"
    _pagina(wiki, "index.md", INDICE)
    _pagina(wiki, "log.md", "# Registro\n")
    (wiki / "raw").mkdir()
    return wiki


def _correr(wiki: Path, *args: str) -> tuple[int, str, str]:
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args, "--dir", str(wiki), "--fecha", FECHA],
                       capture_output=True, timeout=60, check=False)  # fmt: skip
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def _foto(wiki: Path) -> dict[Path, bytes]:
    return {p: p.read_bytes() for p in wiki.rglob("*") if p.is_file()}


def _leer(wiki: Path, rel: str) -> str:
    return (wiki / rel).read_text(encoding="utf-8")


def test_ingiere_fuente(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/norma.md",
            "# Muros de albañilería\n\n## Alcance\n### Definiciones\nTexto sobre muros y albañilería armada.\n")  # fmt: skip
    rc, out, err = _correr(wiki, "--fuente", "raw/norma.md")
    assert rc == 0, err
    assert "pages/sources/muros-de-albanileria.md" in out
    pag = _leer(wiki, "pages/sources/muros-de-albanileria.md")
    fm = wiki_ingest.leer_frontmatter(pag)
    assert fm["type"] == "source" and fm["title"] == "Muros de albañilería"
    assert fm["raw"] == "raw/norma.md" and fm["ingesta"] == "automatica" and fm["estado"] == "pendiente-redaccion"
    assert fm["date_ingested"] == FECHA
    assert "- Alcance" in pag and "  - Definiciones" in pag
    indice = _leer(wiki, "index.md")
    assert "| [[source:muros-de-albanileria]] | pendiente de redacción | 2026-12-02 |" in indice
    assert "> 1 fuentes · 0 entidades · 0 conceptos · actualizado 2026-12-02" in indice
    assert "## [2026-12-02] ingest-auto | Muros de albañilería" in _leer(wiki, "log.md")


def test_titulo_saneado(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/x.md", '# Norma "X" [[entity:falsa]]\ntexto\n')
    rc, _, err = _correr(wiki, "--fuente", "raw/x.md")
    assert rc == 0, err
    [pagina] = (wiki / "pages/sources").glob("*.md")
    texto = pagina.read_text(encoding="utf-8")
    assert wiki_ingest.leer_frontmatter(texto)["title"] == "Norma 'X' entity:falsa"
    assert "[[entity:falsa]]" not in texto


def test_sin_h1_usa_nombre(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/notas-sueltas.txt", "texto sin encabezados\n")
    assert _correr(wiki, "--fuente", "raw/notas-sueltas.txt")[0] == 0
    pag = _leer(wiki, "pages/sources/notas-sueltas.md")
    assert wiki_ingest.leer_frontmatter(pag)["title"] == "notas-sueltas"
    assert "- (sin encabezados)" in pag


def test_slug_repetido(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# Mismo título\nuno\n")
    _pagina(wiki, "raw/b.md", "# Mismo título\ndos\n")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    primera = _leer(wiki, "pages/sources/mismo-titulo.md")
    assert _correr(wiki, "--fuente", "raw/b.md")[0] == 0
    assert _leer(wiki, "pages/sources/mismo-titulo.md") == primera
    assert wiki_ingest.leer_frontmatter(_leer(wiki, "pages/sources/mismo-titulo-2.md"))["raw"] == "raw/b.md"


def test_lee_cp1252(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.txt", "Diseño sísmico sísmico de estructuras".encode("cp1252"))
    rc, _, err = _correr(wiki, "--fuente", "raw/a.txt")
    assert rc == 0, err
    pag = _leer(wiki, "pages/sources/a.md")
    assert wiki_ingest.leer_frontmatter(pag)["title"] == "a"
    assert "sismico" in pag.split("## Términos clave", 1)[1].split("##", 1)[0]


def test_simular_no_escribe(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# Algo\ntexto\n")
    antes = _foto(wiki)
    rc, out, err = _correr(wiki, "--fuente", "raw/a.md", "--simular")
    assert rc == 0, err
    assert "simulado:" in out and "pages/sources/algo.md" in out
    assert _foto(wiki) == antes


def test_sin_indice(tmp_path):
    wiki = tmp_path / "vacio"
    _pagina(wiki, "raw/a.md", "# A\n")
    rc, _, err = _correr(wiki, "--fuente", "raw/a.md")
    assert rc == 1 and "falta index.md" in err


def test_terminos_clave():
    corpus = ["muros de hormigon", "acero estructural"]
    t = wiki_ingest.terminos_clave("albañilería albañilería muros hormigon 2015 de", corpus, n=3)
    assert t[0] == "albanileria" and "2015" not in t and "de" not in t
