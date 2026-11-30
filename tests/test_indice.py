from __future__ import annotations

import csv
import dataclasses

import juguete
from biblioteca_skill import comun, indice
from biblioteca_skill.config import OpcionesReclasificacion


def ficha(rel, **k):
    base = {"ruta": rel, "estado": "ok", "titulo": "Título de prueba", "tipo": "norma", "codigo": "", "organismo": "",
            "anio": "", "disciplina": "", "carpeta": "01_NORMAS", "subcarpeta": "", "nombre_sugerido": "",
            "idioma": "es", "resumen": "", "confianza": "alta", "md": True}  # fmt: skip
    base.update(k)
    return base


def escribir(cfg, nombre, fichas):
    for f in fichas:
        comun.anexar_jsonl(cfg.registros / nombre, f)


def test_manual_manda(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, titulo="A")])
    escribir(cfg, "fichas_manual.jsonl", [ficha(juguete.TRES, titulo="B")])
    escribir(cfg, "fichas_otra.jsonl", [ficha(juguete.TRES, titulo="C")])
    unidas = indice.unir_fichas(cfg)
    assert unidas[juguete.TRES]["titulo"] == "B"
    assert unidas[juguete.TRES]["origen"] == "manual"
    assert (cfg.registros / "fichas_unidas.jsonl").exists()


def test_unir_descarta_errores_y_rutas_viejas(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, estado="error: respuesta_invalida"), ficha("99_REVISAR/ya-no.pdf")])
    assert indice.unir_fichas(cfg) == {}


def test_plan_sin_ficha_confiable(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, confianza="baja")])
    plan = indice.proponer_plan(cfg, indice.unir_fichas(cfg))
    fila = next(f for f in plan if f["unidad"] == juguete.TRES)
    assert fila["destino"] == ""
    assert fila["motivo"].startswith("sin ficha confiable")
    assert all(f["aprobado"] == "" for f in plan)


def test_plan_propone_destino(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, titulo="Documento tres paginas", disciplina="Inventada")])
    plan = indice.proponer_plan(cfg, indice.unir_fichas(cfg))
    fila = next(f for f in plan if f["unidad"] == juguete.TRES)
    # 01_NORMAS va por disciplina (sin perfil, cualquier valor sirve); el nombre es bueno y se conserva
    assert fila["destino"] == "01_NORMAS/Inventada/Documento tres paginas.pdf"
    assert fila["numero"] == 1


def test_plan_no_renombra_protegidos(biblioteca_juguete):
    base = biblioteca_juguete
    rel = "01_NORMAS/compradas/x1.pdf"
    juguete.pdf_texto(base.originales / rel, 1)
    escribir(base, "fichas.jsonl", [ficha(rel, titulo="Muros de prueba", codigo="NCh 9999-2001")])
    assert any(f["unidad"] == rel for f in indice.proponer_plan(base, indice.unir_fichas(base)))
    cfg = dataclasses.replace(base, reclasificacion=OpcionesReclasificacion(no_renombrar=("01_NORMAS/compradas/**",)))
    assert not any(f["unidad"] == rel for f in indice.proponer_plan(cfg, indice.unir_fichas(cfg)))


def test_plan_marca_citada(biblioteca_juguete, tmp_path):
    base = biblioteca_juguete
    citas = tmp_path / "proyectos"
    citas.mkdir()
    (citas / "memoria.md").write_text("Se usó «Documento tres paginas.pdf» como referencia.", encoding="utf-8")
    cfg = dataclasses.replace(base, reclasificacion=OpcionesReclasificacion(buscar_citas_en=(citas,)))
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES)])
    fila = next(f for f in indice.proponer_plan(cfg, indice.unir_fichas(cfg)) if f["unidad"] == juguete.TRES)
    assert fila["citada"] == "si"


def test_plan_destinos_repetidos(biblioteca_juguete):
    cfg = biblioteca_juguete
    otro = "99_REVISAR/sub/Documento tres paginas.pdf"
    juguete.pdf_texto(cfg.originales / otro, 1)
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, disciplina=""), ficha(otro, disciplina="")])
    destinos = [f["destino"] for f in indice.proponer_plan(cfg, indice.unir_fichas(cfg)) if f["destino"]]
    assert len(destinos) == 2 and len(set(destinos)) == 2


def test_indice_enlaces_y_escape(biblioteca_juguete):
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, titulo="Muros | tabla [anexo]", confianza="baja")])
    n = indice.escribir_indice(cfg, indice.unir_fichas(cfg), {})
    assert n >= 1
    principal = (cfg.indice / "INDICE.md").read_text(encoding="utf-8")
    assert "(INDICE_99_REVISAR.md)" in principal
    carpeta = (cfg.indice / "INDICE_99_REVISAR.md").read_text(encoding="utf-8")
    assert "Muros \\| tabla \\[anexo\\]" in carpeta
    assert "](<99_REVISAR/Documento tres paginas.pdf>) ⚠" in carpeta
    with open(cfg.indice / "indice.csv", encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f, delimiter=";"))
    fila = next(x for x in filas if x["ruta"] == juguete.TRES)
    assert fila["titulo"] == "Muros | tabla [anexo]" and fila["carpeta"] == "99_REVISAR"
    # los documentos sin ficha también aparecen, con su nombre como título
    assert any(x["ruta"] == juguete.DOCE and x["titulo"] == "Documento doce paginas" for x in filas)


def test_indice_no_se_indexa_a_si_mismo(biblioteca_juguete):
    cfg = biblioteca_juguete
    indice.escribir_indice(cfg, {}, {})
    indice.escribir_indice(cfg, {}, {})
    with open(cfg.indice / "indice.csv", encoding="utf-8-sig", newline="") as f:
        rutas = [x["ruta"] for x in csv.DictReader(f, delimiter=";")]
    assert "INDICE.md" not in rutas and "indice.csv" not in rutas


def test_indice_csv_neutraliza_formulas(biblioteca_juguete):
    """El contenido es dato: un título que empieza con = no se vuelve fórmula al abrir indice.csv."""
    cfg = biblioteca_juguete
    escribir(cfg, "fichas.jsonl", [ficha(juguete.TRES, titulo='=HYPERLINK("http://x.invalid")', resumen="+1")])
    indice.escribir_indice(cfg, indice.unir_fichas(cfg), {})
    fila = next(x for x in comun.leer_csv(cfg, cfg.indice / "indice.csv") if x["ruta"] == juguete.TRES)
    assert fila["titulo"] == "'=HYPERLINK(\"http://x.invalid\")"
    assert fila["resumen"] == "'+1"
