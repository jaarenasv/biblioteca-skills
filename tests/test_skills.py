from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from biblioteca_skill import cli

RAIZ = Path(__file__).resolve().parent.parent
SKILLS = RAIZ / "skills"
PALABRAS = {"biblioteca": ("library", "biblioteca"), "llm-wiki": ("wiki", "knowledge base")}
# llm-wiki llega en la tarea siguiente: hasta entonces su caso debe fallar
NOMBRES = ["biblioteca", pytest.param("llm-wiki", marks=pytest.mark.xfail(strict=True, reason="llm-wiki aún no está"))]


def frontmatter(texto: str) -> dict[str, str]:
    """Frontmatter YAML simple (`clave: valor` en una línea), suficiente para name y description."""
    assert texto.startswith("---\n"), "SKILL.md debe empezar con frontmatter"
    bloque = texto[4 : texto.index("\n---", 4)]
    datos = {}
    for linea in bloque.splitlines():
        if ":" in linea and not linea.startswith(" "):
            k, v = linea.split(":", 1)
            datos[k.strip()] = v.strip().strip('"')
    return datos


def _skill(nombre: str) -> str:
    return (SKILLS / nombre / "SKILL.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("nombre", NOMBRES)
def test_frontmatter(nombre):
    datos = frontmatter(_skill(nombre))
    assert datos.get("name") == nombre
    descripcion = datos.get("description", "")
    assert 0 < len(descripcion) <= 1024
    for palabra in PALABRAS[nombre]:
        assert palabra in descripcion.lower(), palabra


@pytest.mark.parametrize("nombre", sorted(PALABRAS))
def test_sin_rutas_locales(nombre):
    for p in (SKILLS / nombre).rglob("*"):
        if p.is_file() and p.suffix in (".md", ".py", ".json", ".toml"):
            texto = p.read_text(encoding="utf-8")
            assert not re.search(r"[A-Z]:\\", texto), p
            assert "/Users/" not in texto and "/home/" not in texto, p


def test_versiones_coinciden():
    texto = _skill("biblioteca")
    deps = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    con = re.findall(r'--with "([^"]+)"', texto)
    assert con, "SKILL.md debe traer el comando base con --with"
    assert sorted(set(con)) == sorted(deps)


def test_subcomandos_documentados():
    texto = _skill("biblioteca")
    parser = cli.construir_parser()
    sub = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
    existentes = set(sub.choices)
    citados = set(re.findall(r"biblioteca\.py ([a-z][a-z-]*)", texto))
    assert existentes <= citados, existentes - citados
    assert citados <= existentes, citados - existentes
