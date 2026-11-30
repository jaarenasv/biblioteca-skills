from __future__ import annotations

import shutil
from pathlib import Path
import unicodedata

import juguete
from biblioteca_skill import cli, comun, ingreso


def _arbol(raiz):
    return sorted(p.relative_to(raiz).as_posix() for p in raiz.rglob("*"))


def _plan(cfg, trabajo, destinos: dict[str, str]):
    filas = comun.leer_csv(cfg, trabajo / "plan.csv")
    for f in filas:
        for nombre, destino in destinos.items():
            if f["origen"].endswith(nombre):
                f["destino"] = destino
    comun.escribir_csv(cfg, trabajo / "plan.csv", ["origen", "destino", "nota"], filas)


def test_revisar_detecta_duplicado(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    shutil.copyfile(cfg.originales / juguete.TRES, entrada / "bajado.pdf")
    juguete.pdf_texto(entrada / "nuevo.pdf", 2, "Documento nuevo")
    filas = ingreso.revisar(cfg, tmp_path / "trabajo", [entrada])
    plan = {f["origen"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1]: f for f in comun.leer_csv(cfg, tmp_path / "trabajo" / "plan.csv")}
    assert len(filas) == 2
    assert plan["bajado.pdf"]["destino"] == ""
    assert plan["bajado.pdf"]["nota"].startswith("duplicado de 99_REVISAR/")
    assert not plan["nuevo.pdf"]["nota"].startswith("duplicado")


def test_revisar_duplicado_dentro_del_ingreso(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    entrada = tmp_path / "entrada"
    juguete.pdf_texto(entrada / "a.pdf", 2, "Documento A")
    shutil.copyfile(entrada / "a.pdf", entrada / "b.pdf")
    ingreso.revisar(cfg, tmp_path / "trabajo", [entrada / "a.pdf", entrada / "b.pdf"])
    plan = comun.leer_csv(cfg, tmp_path / "trabajo" / "plan.csv")
    notas = [f["nota"] for f in plan]
    assert sum(n.startswith("duplicado de") for n in notas) == 1


def test_revisar_nfd(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    entrada = tmp_path / "entrada"
    nombre_nfd = unicodedata.normalize("NFD", "Diseño sísmico nuevo.pdf")
    juguete.pdf_texto(entrada / nombre_nfd, 2, "Diseno sismico nuevo")
    nfc = entrada / unicodedata.normalize("NFC", "Diseño sísmico nuevo.pdf")
    filas = ingreso.revisar(cfg, tmp_path / "trabajo", [nfc])
    assert len(filas) == 1
    assert "car." in filas[0]["nota"]
    md = list((tmp_path / "trabajo" / "md").glob("*.md"))
    assert len(md) == 1 and "pagina=2" in md[0].read_text(encoding="utf-8")


def test_revisar_falta_entrada(biblioteca_juguete, tmp_path, monkeypatch):
    cfg = biblioteca_juguete
    monkeypatch.chdir(cfg.raiz)
    trabajo = tmp_path / "trabajo"
    assert cli.main(["revisar", str(trabajo), str(tmp_path / "no-existe.pdf")]) == 2
    assert not (trabajo / "plan.csv").exists()


def _revisar_uno(cfg, tmp_path, nombre="entrante.pdf"):
    entrada = tmp_path / "entrada"
    juguete.pdf_texto(entrada / nombre, 3, "Documento entrante")
    trabajo = tmp_path / "trabajo"
    ingreso.revisar(cfg, trabajo, [entrada / nombre])
    return entrada / nombre, trabajo


def test_ejecutar_mueve_y_registra(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    origen, trabajo = _revisar_uno(cfg, tmp_path)
    destino = "01_NORMAS/NCh 9999-2001 - Prueba.pdf"
    _plan(cfg, trabajo, {"entrante.pdf": destino})
    filas = ingreso.ejecutar(cfg, trabajo)
    assert [f["resultado"] for f in filas] == ["movido"]
    assert (cfg.originales / destino).is_file()
    assert not origen.exists()
    assert "pagina=3" in comun.ruta_md(cfg, destino).read_text(encoding="utf-8")
    registro = comun.leer_csv(cfg, cfg.registros / "registro_ingresos.csv")
    assert registro[-1]["destino"] == destino and registro[-1]["resultado"] == "movido"
    assert (trabajo / "fichas.txt").read_text(encoding="utf-8").strip() == destino
    assert (trabajo / "ocr.txt").read_text(encoding="utf-8").strip() == ""


def test_destino_ocupado_mayusculas(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    (cfg.originales / "01_NORMAS" / "guia.pdf").write_bytes(b"%PDF-1.4 otro")
    origen, trabajo = _revisar_uno(cfg, tmp_path)
    _plan(cfg, trabajo, {"entrante.pdf": "01_NORMAS/Guia.pdf"})
    filas = ingreso.ejecutar(cfg, trabajo)
    assert filas[0]["resultado"] == "destino ocupado (no se sobrescribe)"
    assert origen.exists()
    assert (cfg.originales / "01_NORMAS" / "guia.pdf").read_bytes() == b"%PDF-1.4 otro"


def test_ejecutar_rechaza_fuera_taxonomia(biblioteca_juguete, tmp_path):
    cfg = biblioteca_juguete
    origen, trabajo = _revisar_uno(cfg, tmp_path)
    antes = _arbol(cfg.raiz)
    for destino in ("../fuera.pdf", "OTRA/x.pdf", "01_NORMAS/a:b.pdf", "/01_NORMAS/abs.pdf"):
        _plan(cfg, trabajo, {"entrante.pdf": destino})
        filas = ingreso.ejecutar(cfg, trabajo)
        assert filas[0]["resultado"].startswith("destino inválido"), destino
        assert origen.exists()
    despues = [p for p in _arbol(cfg.raiz) if not p.startswith("registros/registro_ingresos")]
    assert despues == [p for p in antes if not p.startswith("registros/registro_ingresos")]


def test_duplicados_no_borra(biblioteca_juguete):
    cfg = biblioteca_juguete
    antes = _arbol(cfg.originales)
    informe = ingreso.informe_duplicados(cfg)
    assert _arbol(cfg.originales) == antes
    filas = comun.leer_csv(cfg, informe)
    rutas = {f["ruta"] for f in filas}
    assert {juguete.TRES, juguete.COPIA} <= rutas
    assert all(f["ejemplares"] == "2" for f in filas)


def test_plan_guarda_origen_absoluto(biblioteca_juguete, tmp_path, monkeypatch):
    """Persona: `revisar` con una ruta relativa y `ejecutar` desde otra carpeta siguen funcionando."""
    cfg = biblioteca_juguete
    juguete.pdf_texto(tmp_path / "entrada" / "rel.pdf", 3, "Documento relativo")
    monkeypatch.chdir(tmp_path)
    ingreso.revisar(cfg, Path("trabajo"), [Path("entrada")])
    origen = comun.leer_csv(cfg, tmp_path / "trabajo" / "plan.csv")[0]["origen"]
    assert Path(origen).is_absolute()
    _plan(cfg, tmp_path / "trabajo", {"rel.pdf": "01_NORMAS/Relativo.pdf"})
    monkeypatch.chdir(cfg.raiz)
    assert ingreso.ejecutar(cfg, tmp_path / "trabajo")[0]["resultado"] == "movido"
    assert comun.ruta_md(cfg, "01_NORMAS/Relativo.pdf").is_file()
