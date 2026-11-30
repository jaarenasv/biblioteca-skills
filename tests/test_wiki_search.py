from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "skills" / "llm-wiki" / "scripts" / "wiki_search.py"
GIST = "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"


def _buscar(wiki: Path, *args: str, env: dict | None = None) -> str:
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args, "--dir", str(wiki)], capture_output=True,
                       env=env, timeout=60, check=False)  # fmt: skip
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8")


def _pagina(wiki: Path, rel: str, texto: str) -> None:
    p = wiki / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")


def test_excluye_raw_y_ocultas(tmp_path):
    _pagina(tmp_path, "pages/concepts/muros.md", "Los muros de albañilería del ejemplo.")
    _pagina(tmp_path, "raw/fuente.md", "Fuente cruda sobre muros.")
    _pagina(tmp_path, ".obsidian/cache.md", "Caché oculta sobre muros.")
    salida = _buscar(tmp_path, "muros")
    assert "pages/concepts/muros.md" in salida
    assert "raw/fuente.md" not in salida and ".obsidian" not in salida
    assert "raw/fuente.md" in _buscar(tmp_path, "muros", "--include-raw")


def test_acentos(tmp_path):
    _pagina(tmp_path, "pages/concepts/sismo.md", "Diseño sísmico de estructuras de prueba.")
    salida = _buscar(tmp_path, "sismico diseno")
    assert "pages/concepts/sismo.md" in salida
    assert "pages/concepts/sismo.md" in _buscar(tmp_path, "SÍSMICO")


def test_salida_utf8(tmp_path):
    _pagina(tmp_path, "pages/concepts/nino.md", "El niño y la señal: ñandú.")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
    assert "ñandú" in _buscar(tmp_path, "señal", env=env)


def test_atribucion():
    for rel in ("skills/llm-wiki/SKILL.md",):
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        assert "Karpathy" in texto and GIST in texto, rel
