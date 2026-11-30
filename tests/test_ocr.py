from __future__ import annotations

import os
import sys

import pytest

import juguete
from biblioteca_skill import cli, comun, conversion, ocr


def _ocrmypdf_falso(carpeta, monkeypatch):
    """Un `ocrmypdf` falso en el PATH: escribe un sidecar con dos páginas («uno» y «dos»)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    script = carpeta / "falso_ocrmypdf.py"
    script.write_text(
        "import sys\n"
        "a = sys.argv[1:]\n"
        "if '--sidecar' in a:\n"
        "    open(a[a.index('--sidecar') + 1], 'w', encoding='utf-8').write('uno\\fdos')\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        (carpeta / "ocrmypdf.bat").write_text(f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8")
    else:
        lanzador = carpeta / "ocrmypdf"
        lanzador.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        lanzador.chmod(0o755)
    monkeypatch.setenv("PATH", str(carpeta) + os.pathsep + os.environ.get("PATH", ""))


def test_sin_ocrmypdf_avisa(biblioteca_juguete, monkeypatch, capsys):
    cfg = biblioteca_juguete
    monkeypatch.setattr(ocr, "comando_ocrmypdf", lambda: None)
    assert ocr.ocr_por_lotes(cfg, [juguete.ESCANEADO]) == 0
    monkeypatch.chdir(cfg.raiz)
    assert cli.main(["ocr"]) == 2
    salida = capsys.readouterr()
    assert "ocrmypdf no está instalado" in salida.out + salida.err
    assert "pip install ocrmypdf" in salida.out + salida.err


def test_no_reemplaza_md_ajeno(biblioteca_juguete, monkeypatch):
    cfg = biblioteca_juguete
    monkeypatch.setattr(ocr, "comando_ocrmypdf", lambda: ["no-se-usa"])
    md = comun.ruta_md(cfg, juguete.TRES)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_bytes(b"texto ajeno sin marca\n")
    assert ocr.ocr_por_lotes(cfg, [juguete.TRES]) == 0
    assert md.read_bytes() == b"texto ajeno sin marca\n"


def test_reparar_respalda(biblioteca_juguete, monkeypatch, tmp_path):
    cfg = biblioteca_juguete
    _ocrmypdf_falso(tmp_path / "bin", monkeypatch)
    md = comun.ruta_md(cfg, juguete.TRES)
    md.parent.mkdir(parents=True, exist_ok=True)
    cabeza = ocr.MARCA_LOTES + "\n\n"
    cola = "\n<!-- páginas 3–3 -->\n\n<!-- docintake: pagina=1 -->\ntexto bueno\n"
    md.write_text(cabeza + "<!-- páginas 1–2 -->\n\n[sin texto: ocr_fallo]\n" + cola, encoding="utf-8")
    assert ocr.reparar(cfg, [juguete.TRES]) == 1
    nuevo = md.read_text(encoding="utf-8")
    assert nuevo.startswith(cabeza)
    assert nuevo.endswith(cola)
    assert "<!-- docintake: pagina=1 -->\nuno" in nuevo and "<!-- docintake: pagina=2 -->\ndos" in nuevo
    assert "[sin texto" not in nuevo
    respaldos = list((cfg.registros / "respaldos").rglob("*.md"))
    assert len(respaldos) == 1
    assert "[sin texto: ocr_fallo]" in respaldos[0].read_text(encoding="utf-8")


@pytest.mark.ocr
def test_ocr_real(biblioteca_juguete):
    from docintake import ocr_disponible

    if not ocr_disponible():
        if os.environ.get("BIBLIOTECA_OCR_OBLIGATORIO") == "1":
            pytest.fail("OCR obligatorio y no disponible")
        pytest.skip("OCR no disponible en este equipo")
    cfg = biblioteca_juguete
    conversion.convertir_biblioteca(cfg, procesos=2)
    ocr.ocr_por_lotes(cfg, [juguete.ESCANEADO])
    texto = comun.ruta_md(cfg, juguete.ESCANEADO).read_text(encoding="utf-8")
    assert juguete.PALABRA_ESCANEADA.lower() in texto.lower()


def test_lote_informa_por_que_fallo_ocrmypdf(biblioteca_juguete, monkeypatch, tmp_path, capsys):
    """Si ocrmypdf falla, el motivo (código y última línea de su error) queda en el registro y en la salida."""
    cfg = biblioteca_juguete
    carpeta = tmp_path / "bin"
    carpeta.mkdir()
    script = carpeta / "falla.py"
    script.write_text("import sys\nsys.stderr.write('detalle\\nErrorFalso: sin idioma xyz\\n')\nsys.exit(3)\n",
                      encoding="utf-8")  # fmt: skip
    monkeypatch.setattr(ocr, "comando_ocrmypdf", lambda: [sys.executable, str(script)])
    assert ocr.ocr_por_lotes(cfg, [juguete.TRES]) == 0
    registro = comun.leer_jsonl(cfg.texto / "avance_ocr.jsonl")[-1]["r"]
    assert registro["estado"] == "sin_texto"
    assert any("ocrmypdf 3" in m and "ErrorFalso: sin idioma xyz" in m for m in registro["motivos"])
    assert "ErrorFalso: sin idioma xyz" in capsys.readouterr().out


def test_lote_informa_texto_insuficiente(biblioteca_juguete, monkeypatch):
    """Si ocrmypdf termina bien pero docintake no ve texto, el motivo trae su estado y sus avisos."""
    cfg = biblioteca_juguete

    def lote(*a, **k):
        return None, "requiere_ocr (paginas_sin_texto:[1])"

    monkeypatch.setattr(ocr, "comando_ocrmypdf", lambda: ["no-se-usa"])
    monkeypatch.setattr(ocr, "_lote", lote)
    ocr.ocr_por_lotes(cfg, [juguete.TRES])
    registro = comun.leer_jsonl(cfg.texto / "avance_ocr.jsonl")[-1]["r"]
    assert registro["motivos"] == ["páginas 1–3: requiere_ocr (paginas_sin_texto:[1])"]
