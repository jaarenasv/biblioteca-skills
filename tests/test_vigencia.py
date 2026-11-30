from __future__ import annotations

import dataclasses
import socket

from biblioteca_skill import cli, perfil, vigencia
from biblioteca_skill.config import OpcionesVigencia
from test_perfil import EJEMPLO


def _cfg(base):
    archivo = base.registros / "vigencia.csv"
    archivo.write_text("codigo;edicion_vigente;reemplazada_por;fuente;revisado\nNCh 9999;2020;;manual;2026-11-30\n",
                       encoding="utf-8-sig")  # fmt: skip
    return dataclasses.replace(base, vigencia=OpcionesVigencia(archivo), perfil=perfil.cargar_perfil(EJEMPLO))


FICHAS = {
    "01_NORMAS/vieja.pdf": {"codigo": "NCh 9999-2001", "titulo": "Vieja"},
    "01_NORMAS/otra.pdf": {"codigo": "NCh 9998-2010", "titulo": "Otra"},
    "01_NORMAS/NCh 9999-2020 - Vigente.pdf": {"codigo": "", "titulo": "Vigente"},
    "05_LIBROS/libro.pdf": {"codigo": "", "titulo": "Libro"},
}


def test_vigencia_inactiva(biblioteca_juguete, monkeypatch, capsys):
    monkeypatch.chdir(biblioteca_juguete.raiz)
    assert cli.main(["vigencia"]) == 0
    assert "vigencia desactivada" in capsys.readouterr().out
    assert vigencia.cruzar(biblioteca_juguete, FICHAS) == {}


def test_vigencia_cruce(biblioteca_juguete):
    r = vigencia.cruzar(_cfg(biblioteca_juguete), FICHAS)
    assert r["01_NORMAS/vieja.pdf"] == "desactualizada (vigente: 2020)"
    assert r["01_NORMAS/otra.pdf"] == "POR CONFIRMAR"
    assert r["01_NORMAS/NCh 9999-2020 - Vigente.pdf"] == "vigente"  # el código sale del nombre del archivo
    assert "05_LIBROS/libro.pdf" not in r


def test_vigencia_informe(biblioteca_juguete):
    cfg = _cfg(biblioteca_juguete)
    p = vigencia.informe(cfg, vigencia.cruzar(cfg, FICHAS))
    texto = p.read_text(encoding="utf-8")
    assert p == cfg.registros / "vigencia_informe.md"
    assert "desactualizada (vigente: 2020)" in texto and "POR CONFIRMAR" in texto


def test_vigencia_sin_red(biblioteca_juguete, monkeypatch):
    cfg = _cfg(biblioteca_juguete)

    def sin_red(*a, **k):
        raise OSError("sin red en esta prueba")

    monkeypatch.setattr(socket, "socket", sin_red)
    assert vigencia.cruzar(cfg, FICHAS)["01_NORMAS/vieja.pdf"].startswith("desactualizada")


def test_indice_usa_vigencia(biblioteca_juguete, monkeypatch):
    cfg = biblioteca_juguete
    toml = cfg.raiz / "biblioteca.toml"
    texto = toml.read_text(encoding="utf-8").replace('archivo = ""', 'archivo = "perfiles/ingenieria-chile.toml"', 1)
    toml.write_text(texto.replace("activa = false", "activa = true", 1), encoding="utf-8")
    (cfg.registros / "vigencia.csv").write_text("codigo;edicion_vigente;reemplazada_por;fuente;revisado\n"
                                                "NCh 9999;2020;;manual;2026-11-30\n", encoding="utf-8-sig")  # fmt: skip
    (cfg.originales / "01_NORMAS" / "NCh 9999-2001 - Sin ficha.pdf").write_bytes(b"%PDF-1.4")
    monkeypatch.chdir(cfg.raiz)
    assert cli.main(["indice"]) == 0
    from biblioteca_skill import comun

    filas = {f["ruta"]: f for f in comun.leer_csv(cfg, cfg.indice / "indice.csv")}
    assert filas["01_NORMAS/NCh 9999-2001 - Sin ficha.pdf"]["vigencia"] == "desactualizada (vigente: 2020)"
