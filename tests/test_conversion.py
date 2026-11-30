from __future__ import annotations

import dataclasses
import json

import juguete
from biblioteca_skill import comun, conversion
from biblioteca_skill.config import OpcionesConversion


def _sin_ocr(monkeypatch, tmp_path):
    vacio = tmp_path / "sin-ocr"
    vacio.mkdir(exist_ok=True)
    monkeypatch.setenv("PATH", str(vacio))


def test_convertir_espejo(biblioteca_juguete, monkeypatch, tmp_path):
    cfg = biblioteca_juguete
    _sin_ocr(monkeypatch, tmp_path)
    original = cfg.originales / juguete.TRES
    antes = (comun.sha256(original), original.stat().st_mtime_ns)
    estados = conversion.convertir_biblioteca(cfg, procesos=2)
    md = comun.ruta_md(cfg, juguete.TRES)
    assert md.is_file()
    assert "<!-- docintake: pagina=3 -->" in md.read_text(encoding="utf-8")
    assert (comun.sha256(original), original.stat().st_mtime_ns) == antes
    assert estados["ok"] >= 4
    assert comun.ruta_md(cfg, comun.nfc(juguete.NFD)).is_file()  # el NFD del disco se lee y se guarda en NFC
    manifiesto = json.loads((cfg.texto / "manifiesto.json").read_text(encoding="utf-8"))
    assert manifiesto["archivos"][juguete.TRES]["md"] == juguete.TRES + ".md"


def test_convertir_reanuda(biblioteca_juguete, monkeypatch, tmp_path):
    cfg = biblioteca_juguete
    _sin_ocr(monkeypatch, tmp_path)
    conversion.convertir_biblioteca(cfg, procesos=2)
    with open(cfg.texto / "avance.jsonl", "a", encoding="utf-8") as f:
        f.write('{"ruta": "99_REVISAR/cortad')
    llamadas = []
    real = conversion.convertir

    def contar(*a, **k):
        llamadas.append(a)
        return real(*a, **k)

    monkeypatch.setattr(conversion, "convertir", contar)
    conversion.convertir_biblioteca(cfg, procesos=2)
    assert llamadas == []


def test_por_partes_numeracion_real(biblioteca_juguete, monkeypatch, tmp_path):
    _sin_ocr(monkeypatch, tmp_path)
    cfg = dataclasses.replace(
        biblioteca_juguete, conversion=OpcionesConversion(procesos=2, pdf_paginas=5, partes_paginas=4)
    )
    estados = conversion.convertir_biblioteca(cfg)
    assert estados["rechazado"] == 1
    assert conversion.convertir_por_partes(cfg) == 1
    texto = comun.ruta_md(cfg, juguete.DOCE).read_text(encoding="utf-8")
    assert texto.startswith(conversion.MARCA_PARTES)
    assert "pagina=9 -->" in texto and "pagina=12 -->" in texto
    # una segunda pasada no rehace nada
    assert conversion.convertir_por_partes(cfg) == 0


def test_partes_no_sobrescribe(biblioteca_juguete, monkeypatch, tmp_path):
    _sin_ocr(monkeypatch, tmp_path)
    cfg = dataclasses.replace(
        biblioteca_juguete, conversion=OpcionesConversion(procesos=2, pdf_paginas=5, partes_paginas=4)
    )
    conversion.convertir_biblioteca(cfg)
    md = comun.ruta_md(cfg, juguete.DOCE)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_bytes(b"escrito a mano\n")
    assert conversion.convertir_por_partes(cfg) == 0
    assert md.read_bytes() == b"escrito a mano\n"


def test_escaneado_sin_ocr(biblioteca_juguete, monkeypatch, tmp_path):
    cfg = biblioteca_juguete
    _sin_ocr(monkeypatch, tmp_path)
    conversion.convertir_biblioteca(cfg, procesos=2)
    avance = {d["ruta"]: d["r"] for d in comun.leer_jsonl(cfg.texto / "avance.jsonl")}
    assert avance[juguete.ESCANEADO]["estado"] == "requiere_ocr"
    assert not comun.ruta_md(cfg, juguete.ESCANEADO).exists()


def test_a_markdown_pdf_que_no_abre(biblioteca_juguete):
    cfg = biblioteca_juguete
    roto = cfg.originales / "99_REVISAR" / "roto.pdf"
    roto.write_bytes(b"%PDF-1.4 esto no es un pdf")
    r = conversion.a_markdown(cfg, roto)
    assert r.estado.startswith("no_abre: ")
    assert r.texto == ""
