from __future__ import annotations

import juguete
from biblioteca_skill import cli, comun, indice, reclasificar
from test_indice import escribir, ficha


def _arbol(cfg):
    salida = {}
    for raiz in (cfg.originales, cfg.texto):
        for p in raiz.rglob("*"):
            if p.is_file() and not p.name.endswith(".jsonl"):
                salida[p.relative_to(cfg.raiz).as_posix()] = comun.sha256(p)
    return salida


def _plan(cfg, filas):
    """Escribe el plan con las filas dadas (unidad, tipo, destino, aprobado)."""
    completas = []
    for i, f in enumerate(filas, 1):
        completas.append({"numero": i, "unidad": f["unidad"], "tipo": f.get("tipo", "archivo"), "docs": 1,
                          "destino": f["destino"], "motivo": "", "confianza": "alta", "citada": f.get("citada", "no"),
                          "aprobado": f.get("aprobado", "")})  # fmt: skip
    indice.escribir_plan(cfg, completas)


def _md(cfg, rel):
    p = comun.ruta_md(cfg, rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("texto de " + rel, encoding="utf-8")


def test_solo_aprobado(biblioteca_juguete):
    cfg = biblioteca_juguete
    _plan(cfg, [
        {"unidad": juguete.TRES, "destino": "01_NORMAS/Tres.pdf", "aprobado": "si"},
        {"unidad": juguete.DOCE, "destino": "01_NORMAS/Doce.pdf", "aprobado": ""},
        {"unidad": juguete.PAGINA, "destino": "01_NORMAS/Pagina.html", "aprobado": "sí", "citada": "si"},
    ])  # fmt: skip
    filas = reclasificar.ejecutar_plan(cfg, real=True)
    assert [f["unidad"] for f in filas] == [juguete.TRES]
    assert (cfg.originales / "01_NORMAS/Tres.pdf").exists()
    assert (cfg.originales / juguete.DOCE).exists() and (cfg.originales / juguete.PAGINA).exists()


def test_ejecutar_y_revertir_identico(biblioteca_juguete):
    cfg = biblioteca_juguete
    _md(cfg, juguete.TRES)
    _md(cfg, "99_REVISAR/Paquete (descomprimido)/a.pdf")
    juguete.pdf_texto(cfg.originales / "99_REVISAR/Paquete (descomprimido)/a.pdf", 1)
    antes = _arbol(cfg)
    _plan(cfg, [
        {"unidad": juguete.TRES, "destino": "01_NORMAS/Hormigon/Tres.pdf", "aprobado": "x"},
        {"unidad": "99_REVISAR/Paquete (descomprimido)", "tipo": "carpeta", "destino": "05_LIBROS/Paquete",
         "aprobado": "si"},
    ])  # fmt: skip
    filas = reclasificar.ejecutar_plan(cfg, real=True)
    assert [(f["resultado"], f["md"]) for f in filas] == [("movido", "movido"), ("movido", "movido")]
    assert comun.ruta_md(cfg, "01_NORMAS/Hormigon/Tres.pdf").exists()
    assert (cfg.texto / "05_LIBROS/Paquete/a.pdf.md").exists()
    assert _arbol(cfg) != antes
    assert reclasificar.revertir(cfg) == 2
    assert _arbol(cfg) == antes
    assert (cfg.originales / "01_NORMAS").is_dir()  # las carpetas de la taxonomía no se limpian
    assert not (cfg.registros / "registro_reclasificacion.csv").exists()
    assert list(cfg.registros.glob("registro_reclasificacion_revertido_*.csv"))


def test_destino_ocupado_mayusculas(biblioteca_juguete):
    cfg = biblioteca_juguete
    (cfg.originales / "01_NORMAS" / "guia.pdf").write_bytes(b"%PDF-1.4 otro")
    _plan(cfg, [{"unidad": juguete.TRES, "destino": "01_NORMAS/Guia.pdf", "aprobado": "si"}])
    filas = reclasificar.ejecutar_plan(cfg, real=True)
    assert filas[0]["resultado"] == "destino ocupado (no se sobrescribe)"
    assert (cfg.originales / juguete.TRES).exists()
    assert (cfg.originales / "01_NORMAS" / "guia.pdf").read_bytes() == b"%PDF-1.4 otro"


def test_destino_invalido(biblioteca_juguete):
    cfg = biblioteca_juguete
    _plan(cfg, [{"unidad": juguete.TRES, "destino": "../fuera.pdf", "aprobado": "si"}])
    assert reclasificar.ejecutar_plan(cfg, real=True)[0]["resultado"].startswith("destino inválido")
    assert (cfg.originales / juguete.TRES).exists()


def test_simulacion_no_mueve(biblioteca_juguete, monkeypatch):
    cfg = biblioteca_juguete
    _md(cfg, juguete.TRES)
    _plan(cfg, [{"unidad": juguete.TRES, "destino": "01_NORMAS/Tres.pdf", "aprobado": "si"}])
    antes = _arbol(cfg)
    monkeypatch.chdir(cfg.raiz)
    assert cli.main(["reclasificar"]) == 0
    assert _arbol(cfg) == antes
    assert not (cfg.registros / "registro_reclasificacion.csv").exists()


def test_excluir(biblioteca_juguete):
    cfg = biblioteca_juguete
    _plan(cfg, [{"unidad": juguete.TRES, "destino": "01_NORMAS/Tres.pdf", "aprobado": "si"}])
    assert reclasificar.ejecutar_plan(cfg, real=True, excluir="tres") == []


def test_unir_sigue_traslados(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, titulo="Trasladado")])
    _plan(cfg, [{"unidad": juguete.TRES, "destino": "01_NORMAS/Tres.pdf", "aprobado": "si"}])
    reclasificar.ejecutar_plan(cfg, real=True)
    unidas = indice.unir_fichas(cfg)
    assert unidas["01_NORMAS/Tres.pdf"]["titulo"] == "Trasladado"
    assert juguete.TRES not in unidas
