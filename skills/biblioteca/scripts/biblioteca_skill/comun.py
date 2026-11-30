"""Utilidades comunes: rutas con `/`, escritura atómica, respaldos, JSONL, CSV y movimientos seguros."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from biblioteca_skill.config import Config

_PROHIBIDOS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


def configurar_salida() -> None:
    """Consola en UTF-8: un nombre o un extracto con símbolos raros no corta la salida."""
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def rel_posix(p: Path, raiz: Path) -> str:
    """Ruta relativa con `/` y en NFC."""
    return nfc(Path(p).relative_to(raiz).as_posix())


def ruta_md(cfg: Config, rel: str) -> Path:
    """Markdown del espejo para la ruta relativa `rel` de un original: `<texto>/<rel>.md`."""
    return cfg.texto / (rel + ".md")


def escribir_atomico(p: Path, texto: str) -> None:
    """Escribe en un temporal hermano y lo reemplaza de una vez: nunca queda un archivo a medias."""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=p.suffix, dir=p.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def respaldar(cfg: Config, p: Path) -> Path:
    """Copia `p` a `<registros>/respaldos/<fecha>/<ruta>` antes de reemplazarlo. Nunca pisa un respaldo."""
    p = Path(p)
    for base in (cfg.texto, cfg.originales, cfg.raiz):
        try:
            rel = p.resolve().relative_to(base)
            break
        except ValueError:
            continue
    else:
        rel = Path(p.name)
    destino = cfg.registros / "respaldos" / datetime.now().strftime("%Y%m%d-%H%M%S") / rel
    n = 1
    while destino.exists():
        destino = destino.with_name(f"{p.stem} ({n}){p.suffix}")
        n += 1
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(p, destino)
    return destino


def leer_jsonl(p: Path) -> list[dict]:
    """Objetos de un JSONL; salta líneas rotas (como la última de una corrida cortada)."""
    p = Path(p)
    if not p.exists():
        return []
    salida = []
    for linea in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if isinstance(d, dict):
            salida.append(d)
    return salida


def anexar_jsonl(p: Path, d: dict) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
        f.flush()


def leer_csv(cfg: Config, p: Path) -> list[dict]:
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [dict(x) for x in csv.DictReader(f, delimiter=cfg.separador_csv)]


def escribir_csv(cfg: Config, p: Path, campos: list[str], filas: list[dict], *, anexar: bool = False) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not anexar or not p.exists()
    with open(p, "a" if anexar else "w", encoding="utf-8-sig" if nuevo else "utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=cfg.separador_csv, extrasaction="ignore")
        if nuevo:
            w.writeheader()
        w.writerows(filas)


def limpiar_nombre(s: str, n: int) -> str:
    """Nombre de archivo seguro: sin `/ \\ : * ? " < > |` ni controles, espacios simples y a lo más `n` caracteres."""
    s = _PROHIBIDOS.sub("-", nfc(str(s or "")))
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"-{2,}", "-", s)
    return s.strip(" .-")[:n].strip(" .-")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def existente(p: Path) -> Path:
    """La ruta tal como está en disco: prueba la forma dada, NFC y NFD (descargas de macOS, Git Bash)."""
    p = Path(p)
    if p.exists():
        return p
    for forma in ("NFC", "NFD"):
        q = Path(unicodedata.normalize(forma, str(p)))
        if q.exists():
            return q
    return p


def _clave(nombre: str) -> str:
    return nfc(nombre).casefold()


def ocupado(destino: Path) -> bool:
    """El destino existe, o hay un hermano con el mismo nombre salvo mayúsculas o forma Unicode."""
    destino = Path(destino)
    if destino.exists() or existente(destino).exists():
        return True
    padre = destino.parent
    if not padre.is_dir():
        return False
    clave = _clave(destino.name)
    return any(_clave(h.name) == clave for h in padre.iterdir())


def mover_sin_sobrescribir(a: Path, b: Path) -> bool:
    """Mueve `a` a `b` solo si `b` no está ocupado. Devuelve si movió."""
    a, b = Path(a), Path(b)
    if not a.exists() or ocupado(b):
        return False
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(a), str(b))
    return True


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")
