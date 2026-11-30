from __future__ import annotations

import os
import sqlite3

import pytest

from biblioteca_skill import buscador, cli, comun
from biblioteca_skill.conversion import MARCA_PARTES


def _md(cfg, rel, texto):
    p = comun.ruta_md(cfg, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")


def _pag(n, texto):
    return f"<!-- docintake: pagina={n} -->\n{texto}\n"


RELLENO = " Texto de relleno para que el trozo tenga largo suficiente."


def test_buscar_sin_tildes(biblioteca_juguete):
    cfg = biblioteca_juguete
    _md(cfg, "01_NORMAS/a.pdf", _pag(1, "Introducción." + RELLENO) + _pag(2, "Trata del diseño sísmico de muros." + RELLENO))
    assert buscador.indexar(cfg) == (1, 2)
    aciertos = buscador.buscar(cfg, "diseno sismico")
    assert [(a.ruta, a.pagina) for a in aciertos] == [("01_NORMAS/a.pdf", 2)]
    assert "diseño" in aciertos[0].extracto


def test_frase_exacta(biblioteca_juguete):
    cfg = biblioteca_juguete
    _md(cfg, "01_NORMAS/si.pdf", "Este documento habla de la zona tres del mapa." + RELLENO)
    _md(cfg, "01_NORMAS/no.pdf", "Este documento habla de tres zonas del mapa." + RELLENO)
    buscador.indexar(cfg)
    assert [a.ruta for a in buscador.buscar(cfg, '"zona tres"')] == ["01_NORMAS/si.pdf"]
    assert len(buscador.buscar(cfg, "zona tres")) >= 1


def test_consulta_hostil(biblioteca_juguete):
    cfg = biblioteca_juguete
    _md(cfg, "01_NORMAS/a.pdf", "Texto cualquiera." + RELLENO)
    buscador.indexar(cfg)
    assert isinstance(buscador.buscar(cfg, 'NEAR(a b) OR "* AND'), list)
    assert buscador.buscar(cfg, '""') == []
    assert buscador.consulta_fts('uno "dos tres" cuatro') == '"dos tres" "uno" "cuatro"'


def test_trozos_lotes_desfase():
    texto = ("<!-- biblioteca: OCR por lotes -->\n\n<!-- páginas 1–25 -->\n\n" + _pag(1, "a" * 50)
             + "\n<!-- páginas 26–50 -->\n\n" + _pag(1, "b" * 50))  # fmt: skip
    assert [p for p, _ in buscador.trozos(texto)][-2:] == [1, 26]


def test_trozos_partes_sin_desfase():
    texto = MARCA_PARTES + "\n\n<!-- páginas 1–4 (numeración real) -->\n\n" + _pag(1, "a") + _pag(9, "b")
    assert [p for p, _ in buscador.trozos(texto)][-2:] == [1, 9]


def test_trozos_sin_marcas():
    texto = "x" * 7000
    trozos = list(buscador.trozos(texto))
    assert [p for p, _ in trozos] == [0, 0, 0]
    assert all(len(t) <= 3200 for _, t in trozos)


def test_indexar_reemplaza(biblioteca_juguete):
    cfg = biblioteca_juguete
    _md(cfg, "01_NORMAS/viejo.pdf", "Documento viejo sobre hormigón." + RELLENO)
    buscador.indexar(cfg)
    _md(cfg, "01_NORMAS/nuevo.pdf", "Documento nuevo sobre madera." + RELLENO)
    lector = sqlite3.connect(f"file:{(cfg.texto / 'buscador.sqlite').as_posix()}?mode=ro", uri=True)
    try:
        assert lector.execute("SELECT count(*) FROM t").fetchone()[0] == 1
        if os.name == "nt":
            with pytest.raises(cli.ErrorUso) as e:
                buscador.indexar(cfg)
            assert "abierto" in str(e.value)
            assert lector.execute("SELECT count(*) FROM t").fetchone()[0] == 1
        else:
            buscador.indexar(cfg)
            assert lector.execute("SELECT count(*) FROM t").fetchone()[0] == 1  # el lector sigue con el viejo
    finally:
        lector.close()
    if os.name == "nt":
        buscador.indexar(cfg)
    assert [a.ruta for a in buscador.buscar(cfg, "madera")] == ["01_NORMAS/nuevo.pdf"]
    assert not (cfg.texto / "buscador.sqlite.tmp").exists()


def test_buscar_por_carpeta_y_cli(biblioteca_juguete, monkeypatch, capsys):
    cfg = biblioteca_juguete
    _md(cfg, "01_NORMAS/a.pdf", "Hormigón armado en la carpeta uno." + RELLENO)
    _md(cfg, "05_LIBROS/b.pdf", "Hormigón armado en la carpeta cinco." + RELLENO)
    _md(cfg, "raiz.md", "Hormigón en la raíz del espejo, no se indexa." + RELLENO)
    buscador.indexar(cfg)
    assert [a.ruta for a in buscador.buscar(cfg, "hormigon", carpeta="05_LIBROS")] == ["05_LIBROS/b.pdf"]
    monkeypatch.chdir(cfg.raiz)
    assert cli.main(["buscar", "hormigon", "--top", "1"]) == 0
    salida = capsys.readouterr().out
    assert "1. " in salida and "2. " not in salida


def test_buscar_sin_indice(biblioteca_juguete, monkeypatch):
    monkeypatch.chdir(biblioteca_juguete.raiz)
    assert cli.main(["buscar", "algo"]) == 2
