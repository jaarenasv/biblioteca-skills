"""Línea de comandos de la skill `biblioteca`.

Códigos de salida: 0 = ok, 1 = terminó con elementos fallidos, 2 = error de uso o de configuración.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from biblioteca_skill import config
from biblioteca_skill.comun import configurar_salida
from biblioteca_skill.config import Config, ConfigError

DESCRIPCION = (
    "Mantiene una biblioteca técnica: ingreso con duplicados, Markdown con docintake, OCR, fichas, índice, "
    "buscador y reclasificación reversible. Busca biblioteca.toml desde la carpeta actual hacia arriba."
)


class ErrorUso(Exception):
    """Error de uso detectado por un subcomando: sale con 2 y su mensaje."""


def _iniciar(args) -> int:
    destino = config.iniciar(Path(args.carpeta))
    print(f"biblioteca creada: {destino}")
    print("Revisa la taxonomía y las rutas en ese archivo antes de ingresar documentos.")
    return 0


def _doctor(args) -> int:
    from biblioteca_skill import doctor

    try:
        cfg = config.cargar(args.config)
    except ConfigError as e:
        return doctor.diagnosticar(None, str(e))
    return doctor.diagnosticar(cfg)


# nombre -> (ayuda, función que agrega argumentos, función(cfg, args) -> int)
SUBCOMANDOS: dict[str, tuple[str, object, object]] = {}


def subcomando(nombre: str, ayuda: str, argumentos=None):
    def registrar(fn):
        SUBCOMANDOS[nombre] = (ayuda, argumentos, fn)
        return fn

    return registrar


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="biblioteca.py", description=DESCRIPCION)
    p.add_argument("--config", type=Path, help="ruta de biblioteca.toml (por defecto se busca desde la carpeta actual)")
    sub = p.add_subparsers(dest="orden", metavar="subcomando")
    s = sub.add_parser("iniciar", help="crea biblioteca.toml y las carpetas base en una carpeta nueva")
    s.add_argument("carpeta")
    sub.add_parser("doctor", help="comprueba docintake, OCR, 7z, FTS5 y la configuración (sin red)")
    _registrar_modulos()
    for nombre, (ayuda, argumentos, _) in SUBCOMANDOS.items():
        s = sub.add_parser(nombre, help=ayuda)
        if argumentos:
            argumentos(s)
    return p


def _registrar_modulos() -> None:
    """Importa los módulos que registran subcomandos."""
    import importlib

    for modulo in ("conversion", "ocr", "ingreso", "comprimidos", "fichas", "indice", "reclasificar",
                   "buscador", "vigencia"):  # fmt: skip
        try:
            importlib.import_module(f"biblioteca_skill.{modulo}")
        except ModuleNotFoundError as e:
            if e.name != f"biblioteca_skill.{modulo}":
                raise


def main(argv: list[str] | None = None) -> int:
    configurar_salida()
    parser = construir_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    if not args.orden:
        parser.print_help()
        return 2
    try:
        if args.orden == "iniciar":
            return _iniciar(args)
        if args.orden == "doctor":
            return _doctor(args)
        cfg: Config = config.cargar(args.config)
        return int(SUBCOMANDOS[args.orden][2](cfg, args))
    except (ConfigError, ErrorUso) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("interrumpido", file=sys.stderr)
        return 1
