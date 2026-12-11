from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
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


ENTIDAD = ('---\ntype: entity\nname: "Instituto Ficticio"\nsource_count: 1\n---\n# Instituto Ficticio\n\n'
           "Prosa original.\n\n## Fuentes\n- [[source:previa]]\n")  # fmt: skip


def test_enlaza_y_actualiza_existentes(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "pages/entities/instituto-ficticio.md", ENTIDAD)
    _pagina(wiki, "raw/a.md", "# Guía\nEl INSTITUTO FICTICIO publicó la ISO 9001:2015 y la NCh 9999-2001.\n")
    _pagina(wiki, "tools/patrones.txt", "# chilenas\n" r"\bNCh\s?\d+(?:[-.]\d+)*" "\n")
    rc, _, err = _correr(wiki, "--fuente", "raw/a.md")
    assert rc == 0, err
    pag = _leer(wiki, "pages/sources/guia.md")
    for enlace in ("[[entity:instituto-ficticio]]", "[[entity:iso-9001-2015]]", "[[entity:nch-9999-2001]]"):
        assert enlace in pag
    ent = _leer(wiki, "pages/entities/instituto-ficticio.md")
    assert "source_count: 2" in ent and "- [[source:previa]]\n- [[source:guia]]" in ent and "Prosa original." in ent
    assert not (wiki / "pages/entities/iso-9001-2015.md").exists()
    assert "[[entity:instituto-ficticio]]" in _leer(wiki, "log.md")


def test_agregar_fuente_sin_seccion(tmp_path):
    p = _pagina(tmp_path, "pages/concepts/c.md", "---\ntype: concept\nname: \"C\"\n---\n# C\n\nProsa.\n")
    assert wiki_ingest.agregar_fuente(p, "x") is True
    texto = p.read_text(encoding="utf-8")
    assert texto.endswith("Prosa.\n\n## Fuentes\n- [[source:x]]\n") and "source_count" not in texto
    assert wiki_ingest.agregar_fuente(p, "x") is False
    assert p.read_text(encoding="utf-8") == texto


def test_codigo_coincide_con_pagina(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "pages/entities/iso-9001-2015.md", "---\ntype: entity\nname: \"Norma de calidad\"\n---\n# N\n")
    _pagina(wiki, "raw/a.md", "# Guía\nSegún ISO 9001:2015 y otra vez ISO 9001:2015.\n")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    assert _leer(wiki, "pages/sources/guia.md").count("[[entity:iso-9001-2015]]") == 1
    assert "[[source:guia]]" in _leer(wiki, "pages/entities/iso-9001-2015.md")


def test_patron_invalido(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "tools/patrones.txt", "(\n")
    _pagina(wiki, "raw/a.md", "# Guía\ntexto\n")
    rc, _, err = _correr(wiki, "--fuente", "raw/a.md")
    assert rc == 0 and "patrones.txt" in err
    assert (wiki / "pages/sources/guia.md").exists()


def test_nombre_corto_no_enlaza(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "pages/entities/en.md", "---\ntype: entity\nname: \"EN\"\n---\n# EN\n")
    _pagina(wiki, "raw/a.md", "# Guía\nEsto está en el texto.\n")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    assert "[[entity:en]]" not in _leer(wiki, "pages/sources/guia.md")


def test_pendientes_idempotente(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# A\ntexto")
    _pagina(wiki, "raw/b.txt", "texto b")
    _pagina(wiki, "raw/assets/c.md", "# imagen")
    _pagina(wiki, "raw/otro.bin", "x")
    rc, out, err = _correr(wiki, "--pendientes")
    assert rc == 0, err
    assert out.count("ingerida ") == 2
    foto = _foto(wiki)
    rc, out, _ = _correr(wiki, "--pendientes")
    assert rc == 0 and out == ""
    assert _foto(wiki) == foto
    assert len(list((wiki / "pages/sources").glob("*.md"))) == 2


def test_fuente_ya_ingerida(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# A\ntexto")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    foto = _foto(wiki)
    rc, out, _ = _correr(wiki, "--fuente", "raw/a.md")
    assert rc == 0 and "ya ingerida: raw/a.md" in out
    assert _foto(wiki) == foto


def test_fuente_fuera_de_raw(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(tmp_path, "fuera.md", "# Secreto\n")
    for ruta in ("../fuera.md", "index.md"):
        rc, _, err = _correr(wiki, "--fuente", ruta)
        assert rc == 1 and "fuera de raw/" in err
    assert not (wiki / "pages/sources").exists()


def test_omite_symlink(tmp_path):
    wiki = _wiki(tmp_path)
    fuera = _pagina(tmp_path, "fuera.md", "# Secreto\n")
    try:
        os.symlink(fuera, wiki / "raw" / "enlace.md")
    except OSError:
        pytest.skip("sin permiso para crear enlaces simbólicos")
    rc, out, _ = _correr(wiki, "--pendientes")
    assert rc == 0 and out == ""
    rc, _, err = _correr(wiki, "--fuente", "raw/enlace.md")
    assert rc == 1 and "fuera de raw/" in err


def test_bloqueo(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# A\n")
    lock = _pagina(wiki, ".wiki_ingest.lock", "123")
    rc, out, _ = _correr(wiki, "--pendientes")
    assert rc == 0 and "otra ingesta en curso" in out
    assert not (wiki / "pages/sources").exists()
    viejo = time.time() - 7200
    os.utime(lock, (viejo, viejo))
    rc, out, err = _correr(wiki, "--pendientes")
    assert rc == 0 and "ingerida raw/a.md" in out, err
    assert not lock.exists()


def test_convierte_con_convertidor(tmp_path):
    wiki = _wiki(tmp_path)
    original = _pagina(wiki, "raw/n.pdf", b"%PDF-1.4 falso")
    mensajes, errores = wiki_ingest.convertir_pendientes(wiki, lambda p: ("ok", "# Norma\nTexto"), False)
    assert errores == 0 and any("raw/texto/n.pdf.md" in m for m in mensajes)
    convertido = wiki / "raw/texto/n.pdf.md"
    assert convertido.read_text(encoding="utf-8").splitlines()[0] == "<!-- wiki_ingest: original=raw/n.pdf -->"
    assert original.read_bytes() == b"%PDF-1.4 falso"
    assert wiki_ingest.convertir_pendientes(wiki, lambda p: ("ok", "otro"), False) == ([], 0)
    wiki_ingest.ingerir(wiki, convertido, FECHA)
    pag = _leer(wiki, "pages/sources/norma.md")
    assert wiki_ingest.leer_frontmatter(pag)["original"] == "raw/n.pdf"


def test_sin_docintake(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/n.pdf", b"%PDF")
    mensajes, errores = wiki_ingest.convertir_pendientes(wiki, None, False)
    assert mensajes == ["omitido (sin docintake): raw/n.pdf"] and errores == 0
    assert not (wiki / "raw/texto").exists()


def test_conversion_fallida(tmp_path):
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/n.pdf", b"%PDF")
    mensajes, errores = wiki_ingest.convertir_pendientes(wiki, lambda p: ("requiere_ocr", ""), False)
    assert errores == 1 and "requiere_ocr" in mensajes[0]
    assert not (wiki / "raw/texto").exists()


def test_cargar_docintake():
    assert callable(wiki_ingest.cargar_docintake())


def test_revision_paginas_sin_raw_bloquean_pendientes(tmp_path):  # hallazgo 1
    wiki = _wiki(tmp_path)
    _pagina(wiki, "pages/sources/manual.md", "---\ntype: source\ntitle: \"Manual\"\n---\n# Manual\n")
    _pagina(wiki, "raw/a.md", "# A\ntexto")
    foto = _foto(wiki)
    rc, _, err = _correr(wiki, "--pendientes")
    assert rc == 1 and "sin raw:" in err and "pages/sources/manual.md" in err
    assert _foto(wiki) == foto


def test_revision_crlf(tmp_path):  # hallazgo 2
    wiki = _wiki(tmp_path)
    ent = _pagina(wiki, "pages/entities/instituto-ficticio.md", ENTIDAD.replace("\n", "\r\n").encode("utf-8"))
    _pagina(wiki, "raw/a.md", "# Guía\nEl Instituto Ficticio dice algo.\n")
    assert _correr(wiki, "--pendientes")[0] == 0
    datos = ent.read_bytes()
    assert datos.count(b"## Fuentes") == 1 and b"source_count: 2" in datos
    assert b"\n" not in datos.replace(b"\r\n", b"")
    fuente = wiki / "pages/sources/guia.md"
    fuente.write_bytes(fuente.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    rc, out, _ = _correr(wiki, "--pendientes")
    assert rc == 0 and out == ""
    assert ent.read_bytes() == datos


def test_revision_frontmatter_escapado(tmp_path):  # hallazgo 3
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "# Cuatro\\\ntexto\n")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    [pagina] = (wiki / "pages/sources").glob("*.md")
    texto = pagina.read_text(encoding="utf-8")
    assert 'title: "Cuatro\\\\"' in texto
    assert wiki_ingest.leer_frontmatter(texto)["title"] == "Cuatro\\"
    _pagina(wiki, "raw/b.md", "<!-- wiki_ingest: original=x\"\ny: z -->\n# B\n")
    assert _correr(wiki, "--fuente", "raw/b.md")[0] == 0
    assert "\ny: z" not in _leer(wiki, "pages/sources/b.md").split("\n---", 1)[0]


def test_revision_separadores_unicode_no_inyectan(tmp_path):  # revisión de seguridad
    wiki = _wiki(tmp_path)
    _pagina(wiki, "raw/a.md", "<!-- wiki_ingest: original=x estado: redactada -->\n# T estado: falso\x85y\n")
    assert _correr(wiki, "--fuente", "raw/a.md")[0] == 0
    [pagina] = (wiki / "pages/sources").glob("*.md")
    texto = pagina.read_text(encoding="utf-8")
    fm = wiki_ingest.leer_frontmatter(texto)
    assert fm["estado"] == "pendiente-redaccion" and fm["original"] == "x estado: redactada"
    cabecera = texto.split("\n---", 1)[0]
    assert not any(c in cabecera for c in "  \x85")
    _pagina(wiki, "raw/b c.md", "# B\n")
    rc, _, err = _correr(wiki, "--fuente", "raw/b c.md")
    assert rc == 1 and "no admitido" in err


def test_revision_bloqueo_se_refresca(tmp_path):  # hallazgo 4
    wiki = _wiki(tmp_path)
    assert wiki_ingest.tomar_bloqueo(wiki)
    lock = wiki / ".wiki_ingest.lock"
    viejo = time.time() - 7200
    os.utime(lock, (viejo, viejo))
    wiki_ingest.refrescar_bloqueo(wiki)
    assert time.time() - lock.stat().st_mtime < 60
    assert not wiki_ingest.tomar_bloqueo(wiki)
    wiki_ingest.soltar_bloqueo(wiki)


def test_revision_no_refresca_bloqueo_ajeno(tmp_path):  # revisión de seguridad
    wiki = _wiki(tmp_path)
    lock = _pagina(wiki, ".wiki_ingest.lock", "999999")
    viejo = time.time() - 7200
    os.utime(lock, (viejo, viejo))
    wiki_ingest.refrescar_bloqueo(wiki)
    assert time.time() - lock.stat().st_mtime > 3600


def test_revision_fallo_de_conversion_no_se_repite(tmp_path):  # hallazgo 5
    wiki = _wiki(tmp_path)
    pdf = _pagina(wiki, "raw/n.pdf", b"%PDF")
    llamadas = []

    def falla(p):
        llamadas.append(p)
        return "requiere_ocr", ""

    assert wiki_ingest.convertir_pendientes(wiki, falla, False)[1] == 1
    assert wiki_ingest.convertir_pendientes(wiki, falla, False) == ([], 0)
    assert wiki_ingest.convertir_pendientes(wiki, None, False) == ([], 0)
    assert len(llamadas) == 1
    pdf.write_bytes(b"%PDF cambiado")
    assert wiki_ingest.convertir_pendientes(wiki, falla, False)[1] == 1
    assert len(llamadas) == 2


def test_revision_indice_y_log_no_utf8_y_sin_duplicar(tmp_path):  # hallazgo 6
    wiki = _wiki(tmp_path)
    (wiki / "index.md").write_bytes(INDICE.replace("Índice", "Índice ñ").encode("cp1252"))
    _pagina(wiki, "raw/a.md", "# A\ntexto")
    rc, _, err = _correr(wiki, "--pendientes")
    assert rc == 0, err
    wiki_ingest.actualizar_indice(wiki, "a", FECHA)
    wiki_ingest.anotar_log(wiki, "A", "raw/a.md", "a", [], FECHA)
    assert _leer(wiki, "index.md").count("[[source:a]]") == 1
    assert _leer(wiki, "log.md").count("[[source:a]]") == 1


def test_documentado():
    skill = (RAIZ / "skills/llm-wiki/SKILL.md").read_text(encoding="utf-8")
    ops = (RAIZ / "skills/llm-wiki/references/operations.md").read_text(encoding="utf-8")
    assert "scripts/wiki_ingest.py" in skill and "tools/wiki_ingest.py" in skill and "pendiente-redaccion" in skill
    assert "## Ingesta automática" in ops and "pendiente-redaccion" in ops
    assert "wiki_ingest.py" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
