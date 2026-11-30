"""`doctor`: comprueba el entorno y la configuración sin hacer peticiones de red."""

from __future__ import annotations

import shutil
import sqlite3
from importlib.metadata import PackageNotFoundError, version

from biblioteca_skill.config import Config

AVISO_REMOTO = (
    "AVISO: el clasificador apunta a un host que no es local ({host}); el texto de los documentos saldrá "
    "de este equipo. No lo uses con documentos con licencia o confidenciales."
)


def fts5_disponible() -> bool:
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x, tokenize='unicode61 remove_diacritics 2')")
        c.close()
        return True
    except sqlite3.Error:
        return False


def aviso_remoto(cfg: Config) -> str | None:
    c = cfg.clasificador
    if c is None or c.es_local:
        return None
    from urllib.parse import urlparse

    return AVISO_REMOTO.format(host=urlparse(c.url).hostname)


def diagnosticar(cfg: Config | None, error: str | None = None) -> int:
    """Imprime el diagnóstico. Devuelve 0 con una configuración válida y 2 si falta o es inválida."""
    try:
        import docintake
        from docintake import ocr_disponible

        try:
            v = version("docintake")
        except PackageNotFoundError:
            v = getattr(docintake, "__version__", "?")
        print(f"docintake: {v}")
        ocr = ocr_disponible()
    except ImportError:
        print("docintake: NO instalado (usa el comando base de la skill con uv run --with docintake)")
        ocr = False
    if ocr:
        print("OCR: disponible (ocrmypdf y tesseract con spa y eng)")
    else:
        print(
            "OCR: no disponible. Instala tesseract (con los idiomas spa y eng) y ocrmypdf; "
            "con docintake >= 0.2, `python -m docintake doctor` dice qué falta. Sin OCR, los escaneados quedan "
            "como requiere_ocr y lo demás funciona."
        )
    siete = shutil.which("7z") or shutil.which("7za")
    print("7z: " + ("disponible" if siete else "no disponible (.7z y .rar se omiten; .zip funciona igual)"))
    print("SQLite FTS5: " + ("disponible" if fts5_disponible() else "NO disponible (el buscador no funcionará)"))
    if cfg is None:
        print(f"configuración: {error}")
        return 2
    print(f"configuración: {cfg.raiz} ({cfg.nombre})")
    print(f"  originales: {cfg.originales}")
    print(f"  texto: {cfg.texto}")
    print(f"  registros: {cfg.registros}")
    print(f"  perfil: {cfg.perfil.nombre}")
    if cfg.clasificador is None:
        print("clasificador: sin configurar (las fichas se escriben a mano en registros/fichas_manual.jsonl)")
    else:
        print(f"clasificador: {cfg.clasificador.url} (modelo {cfg.clasificador.modelo or 'por defecto'})")
        aviso = aviso_remoto(cfg)
        if aviso:
            print(aviso)
    print("vigencia: " + ("activa" if cfg.vigencia else "desactivada"))
    return 0
