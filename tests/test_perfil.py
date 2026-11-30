from __future__ import annotations

import re
from pathlib import Path

from biblioteca_skill import perfil
from biblioteca_skill.perfil import Codigo

EJEMPLO = Path(__file__).resolve().parent.parent / "skills" / "biblioteca" / "perfiles" / "ingenieria-chile.toml"
PROHIBIDOS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def test_reconoce_norma_chilena():
    p = perfil.cargar_perfil(EJEMPLO)
    assert perfil.reconocer_codigo(p, "NCh9999-2-2001 algo") == Codigo("norma_chilena", "9999", "2", "2001")
    c = perfil.reconocer_codigo(p, "nch 9999 of 01")
    assert c is not None and c.numero == "9999" and c.anio == "2001"
    assert perfil.reconocer_codigo(p, "NCh 9999-2001").parte == ""


def test_reconoce_ley_y_decreto():
    p = perfil.cargar_perfil(EJEMPLO)
    assert perfil.reconocer_codigo(p, "Ley 99999 de 2001").tipo == "ley"
    assert perfil.reconocer_codigo(p, "DS 999 2010").tipo == "decreto"
    assert perfil.reconocer_codigo(p, "texto sin codigo") is None


def test_nombre_propuesto_respeta_tope():
    p = perfil.cargar_perfil(EJEMPLO)
    ficha = {"codigo": "NCh 9999-2001", "titulo": "Muros: diseño / cálculo " + "x" * 300, "anio": "2001"}
    nombre = perfil.nombre_propuesto(p, ficha, 60)
    assert len(nombre) <= 60
    assert not PROHIBIDOS.search(nombre)
    assert nombre.startswith("NCh 9999-2001 - Muros")


def test_nombre_libro_y_catalogo():
    p = perfil.cargar_perfil(EJEMPLO)
    libro = {"tipo": "libro", "autores": "Pérez", "edicion": "2a ed.", "anio": "2010", "titulo": "Hormigón"}
    assert perfil.nombre_propuesto(p, libro, 120) == "Pérez 2a ed. 2010 - Hormigón"
    cat = {"tipo": "catalogo", "organismo": "Fabricante X", "titulo": "Anclajes"}
    assert perfil.nombre_propuesto(p, cat, 120) == "Fabricante X - Anclajes"


def test_perfil_generico():
    p = perfil.cargar_perfil(None)
    assert p is perfil.PERFIL_GENERICO
    ficha = {"codigo": "", "organismo": "Organismo X", "anio": "2020", "titulo": "Guía de prueba"}
    assert perfil.nombre_propuesto(p, ficha, 120) == "Organismo X 2020 - Guía de prueba"
    ficha["codigo"] = "ABC 12"
    assert perfil.nombre_propuesto(p, ficha, 120) == "ABC 12 2020 - Guía de prueba"


def test_perfil_sin_datos():
    texto = EJEMPLO.read_text(encoding="utf-8")
    assert not re.search(r"\b(NCh|Ley|DS)\s*\d", texto)
    assert "http" not in texto
