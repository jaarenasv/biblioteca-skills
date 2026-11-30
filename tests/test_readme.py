from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path

import juguete
from biblioteca_skill import cli, comun, config

RAIZ = Path(__file__).resolve().parent.parent
GIST = "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"


def _leer(nombre: str) -> str:
    return (RAIZ / nombre).read_text(encoding="utf-8")


def bloques(texto: str) -> list[str]:
    return re.findall(r"^```[a-z]*\n(.*?)^```", texto, re.MULTILINE | re.DOTALL)


def test_readme_bloques_identicos():
    en, es = bloques(_leer("README.md")), bloques(_leer("README.es.md"))
    assert en, "README.md sin bloques de código"
    assert en == es


def test_enlaces_cruzados():
    assert "(README.es.md)" in _leer("README.md").splitlines()[0]
    assert "(README.md)" in _leer("README.es.md").splitlines()[0]


def test_atribucion_documentos():
    for nombre in ("README.md", "README.es.md", "NOTICE"):
        texto = _leer(nombre)
        assert "Karpathy" in texto and GIST in texto, nombre


def _inicio_rapido() -> list[str]:
    texto = _leer("README.md")
    seccion = texto.split("## Quick start", 1)[1]
    return bloques(seccion)[0].splitlines()


def test_readme_recorrido(tmp_path, monkeypatch, capsys):
    """Ejecuta el «Quick start» del README tal como está, con cli.main en vez de uv run."""
    ejemplo = juguete.pdf_texto(tmp_path / "descargas" / "example.pdf", 2, "Example standard")
    base = tmp_path / "trabajo"
    base.mkdir()
    monkeypatch.chdir(base)
    vistos = []
    for linea in _inicio_rapido():
        linea = linea.strip()
        if not linea or linea.startswith(("SKILL=", "biblioteca()")):
            continue
        if linea.startswith("# destino:"):
            destino = linea.split(":", 1)[1].strip()
            plan = Path("..", "intake", "plan.csv")
            cfg = config.cargar()
            filas = comun.leer_csv(cfg, plan)
            assert len(filas) == 1
            filas[0]["destino"] = destino
            comun.escribir_csv(cfg, plan, ["origen", "destino", "nota"], filas)
            vistos.append("destino")
            continue
        if linea.startswith("#"):
            continue
        partes = shlex.split(linea.split("  #")[0])
        if partes[0] == "cd":
            monkeypatch.chdir(Path(partes[1]))
        elif partes[0] == "mkdir":
            Path(partes[-1]).mkdir(parents=True, exist_ok=True)
        elif partes[0] == "cp":
            shutil.copy(ejemplo, partes[-1])
        elif partes[0] == "biblioteca":
            assert cli.main(partes[1:]) == 0, linea
            vistos.append(partes[1])
        else:
            raise AssertionError(f"comando no previsto en el inicio rápido: {linea}")
    assert vistos == ["iniciar", "revisar", "destino", "ejecutar", "indice", "indexar", "buscar"]
    salida = capsys.readouterr().out
    assert "01_NORMAS/" in salida.rsplit("documentos:", 1)[-1]
