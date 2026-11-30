"""`descomprimir`: cada `X.zip` (y `.7z`/`.rar` si hay `7z`) se extrae a la carpeta hermana `X (descomprimido)`.

El comprimido se conserva. Los zip se extraen con la biblioteca estándar y de forma segura: sin rutas
`..` ni absolutas, con tope de bytes y de archivos, y sin sobrescribir. Dos pasadas para los anidados.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from biblioteca_skill import cli
from biblioteca_skill.comun import ahora, escribir_csv, rel_posix
from biblioteca_skill.config import Config

EXTENSIONES = (".zip", ".7z", ".rar")
SUFIJO = " (descomprimido)"
CAMPOS = ["fecha", "comprimido", "carpeta", "estado", "archivos"]


class ZipInseguro(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


def _insegura(nombre: str) -> bool:
    n = nombre.replace("\\", "/")
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        return True
    return any(parte == ".." for parte in n.split("/"))


def extraer_zip_seguro(zip: Path, destino: Path, *, max_bytes: int = 2 * 2**30, max_archivos: int = 10_000) -> int:
    """Extrae `zip` dentro de `destino`. Lanza `ZipInseguro("ruta insegura" | "tope")`. Devuelve los archivos escritos."""
    with zipfile.ZipFile(zip) as z:
        miembros = [i for i in z.infolist() if not i.is_dir()]
        if any(_insegura(i.filename) for i in z.infolist()):
            raise ZipInseguro("ruta insegura")
        if len(miembros) > max_archivos or sum(i.file_size for i in miembros) > max_bytes:
            raise ZipInseguro("tope")
        destino.mkdir(parents=True, exist_ok=True)
        base = destino.resolve()
        total = escritos = 0
        for info in miembros:
            salida = (destino / info.filename.replace("\\", "/")).resolve()
            if base not in salida.parents:
                raise ZipInseguro("ruta insegura")
            if salida.exists():
                continue  # nunca se sobrescribe
            salida.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as origen, open(salida, "xb") as f:
                while bloque := origen.read(1 << 16):
                    total += len(bloque)
                    if total > max_bytes:  # el encabezado puede mentir: se cuenta lo que de verdad sale
                        raise ZipInseguro("tope")
                    f.write(bloque)
            escritos += 1
        return escritos


def _siete() -> str | None:
    return shutil.which("7z") or shutil.which("7za")


def _pendientes(cfg: Config) -> list[Path]:
    return sorted(
        p for p in cfg.originales.rglob("*")
        if p.is_file() and p.suffix.lower() in EXTENSIONES and not p.with_name(p.stem + SUFIJO).exists()
    )  # fmt: skip


def _uno(p: Path, destino: Path) -> str:
    if p.suffix.lower() == ".zip":
        try:
            extraer_zip_seguro(p, destino)
            return "ok"
        except ZipInseguro as e:
            shutil.rmtree(destino, ignore_errors=True)  # solo lo extraído en esta corrida
            return f"error: {e.motivo}"
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as e:
            shutil.rmtree(destino, ignore_errors=True)
            return f"error: {type(e).__name__}"
    siete = _siete()
    if not siete:
        return "omitido: falta 7z"
    r = subprocess.run([siete, "x", str(p), f"-o{destino}", "-aos", "-y", "-p-"], capture_output=True,
                       text=True, errors="replace", stdin=subprocess.DEVNULL, check=False)  # fmt: skip
    return "ok" if r.returncode == 0 else f"error: 7z {r.returncode}"


def descomprimir(cfg: Config, *, ejecutar: bool) -> list[dict]:
    filas: list[dict] = []
    vistos: set[Path] = set()
    for _ in range(2 if ejecutar else 1):
        for p in _pendientes(cfg):
            if p in vistos:
                continue
            vistos.add(p)
            destino = p.with_name(p.stem + SUFIJO)
            estado = _uno(p, destino) if ejecutar else "simulado"
            n = sum(1 for f in destino.rglob("*") if f.is_file()) if ejecutar and destino.exists() else 0
            filas.append({"fecha": ahora(), "comprimido": rel_posix(p, cfg.originales),
                          "carpeta": rel_posix(destino, cfg.originales), "estado": estado, "archivos": n})  # fmt: skip
            print(f"{estado} | {n} archivos | {rel_posix(p, cfg.originales)}", flush=True)
    if ejecutar and filas:
        escribir_csv(cfg, cfg.registros / "registro_descompresion.csv", CAMPOS, filas, anexar=True)
    if not ejecutar and filas:
        print("simulación: nada se extrajo; usa --ejecutar para descomprimir")
    return filas


def _args(p) -> None:
    p.add_argument("--ejecutar", action="store_true", help="extrae de verdad (sin esto, solo simula)")


@cli.subcomando("descomprimir", "extrae los comprimidos a «X (descomprimido)», sin borrar el comprimido", _args)
def _cmd(cfg: Config, args) -> int:
    filas = descomprimir(cfg, ejecutar=args.ejecutar)
    return 1 if any(f["estado"].startswith("error") for f in filas) else 0
