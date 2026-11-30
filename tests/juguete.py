"""Biblioteca de juguete para las pruebas: todo sintético, con códigos ficticios."""

from __future__ import annotations

import shutil
import unicodedata
from pathlib import Path

TRES = "99_REVISAR/Documento tres paginas.pdf"
DOCE = "99_REVISAR/Documento doce paginas.pdf"
ESCANEADO = "99_REVISAR/Escaneado.pdf"
NOTA = "99_REVISAR/Nota de prueba.txt"
PAGINA = "99_REVISAR/Pagina de prueba.html"
COPIA = "99_REVISAR/Copia exacta.pdf"
NFD = unicodedata.normalize("NFD", "99_REVISAR/Diseño sísmico.pdf")
PALABRA_ESCANEADA = "ARCILLA"

_FRASE = (
    "Documento de prueba sintetico para una biblioteca de juguete. Trata del diseno de muros "
    "de albanileria ficticios y de la norma inventada NCh 9999-2001. "
)


def pdf_texto(destino: Path, paginas: int, titulo: str = "Documento de prueba") -> Path:
    """PDF con texto real en cada página (fuente base, sin archivos externos)."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for i in range(1, paginas + 1):
        pdf.add_page()
        pdf.multi_cell(0, 8, f"{titulo}. Pagina {i} de {paginas}. " + _FRASE * 3)
    destino.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(destino))
    return destino


def pdf_escaneado(destino: Path, palabra: str = PALABRA_ESCANEADA) -> Path:
    """PDF de una página que solo trae una imagen con texto impreso (sin capa de texto).

    Lleva tres líneas y no una palabra sola: docintake cuenta como «sin texto» una página con imagen y
    menos de 20 caracteres alfanuméricos, así que una palabra reconocida por el OCR no bastaría."""
    from fpdf import FPDF
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1240, 640), "white")
    dib = ImageDraw.Draw(img)
    try:
        fuente = ImageFont.load_default(size=90)
    except TypeError:  # Pillow antiguo
        fuente = ImageFont.load_default()
    for i, linea in enumerate((palabra, "MUESTRA SINTETICA", "PAGINA ESCANEADA")):
        dib.text((60, 60 + i * 190), linea, fill="black", font=fuente)
    pdf = FPDF()
    pdf.add_page()
    pdf.image(img, x=10, y=20, w=190)
    destino.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(destino))
    return destino


def poblar(originales: Path) -> None:
    pdf_texto(originales / TRES, 3, "Documento tres paginas")
    pdf_texto(originales / DOCE, 12, "Documento doce paginas")
    pdf_escaneado(originales / ESCANEADO)
    (originales / NOTA).write_text("Nota de prueba. " + _FRASE * 4, encoding="utf-8")
    (originales / PAGINA).write_text(
        "<html><body><h1>Pagina de prueba</h1><p>" + _FRASE * 4 + "</p></body></html>", encoding="utf-8"
    )
    shutil.copyfile(originales / TRES, originales / COPIA)
    pdf_texto(originales / NFD, 2, "Diseno sismico de prueba")
