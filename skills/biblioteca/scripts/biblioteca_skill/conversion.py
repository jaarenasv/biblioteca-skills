"""Conversión a Markdown con docintake: espejo completo (`convertir`) y PDF grandes por partes (`partes`).

Los originales nunca se modifican. El espejo es `<texto>/<ruta>.md`; el avance queda en
`<texto>/avance.jsonl` (reanudable) y el estado final en `<texto>/manifiesto.json`.
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from docintake import Limites, convertir

from biblioteca_skill import cli
from biblioteca_skill.comun import anexar_jsonl, escribir_atomico, existente, leer_jsonl, rel_posix, ruta_md
from biblioteca_skill.config import Config

MARCA_PARTES = "<!-- biblioteca: convertido por partes (numeración real) -->"
PAGINA = re.compile(r"<!-- docintake: pagina=(\d+) -->")
TEXTO_OK = ("ok", "parcial")
# Salidas del índice cuando vive dentro de los originales: no son documentos de la biblioteca.
_PROPIOS = re.compile(r"^(INDICE(_.+)?\.md|indice\.csv|biblioteca\.toml)$", re.IGNORECASE)


@dataclass(frozen=True)
class Conversion:
    texto: str
    estado: str
    paginas: int | None


def limites(cfg: Config) -> Limites:
    return Limites(pdf_paginas=cfg.conversion.pdf_paginas, archivo_bytes=cfg.conversion.archivo_mb * 2**20)


def _abrir_pdf(archivo: Path):
    from pypdf import PdfReader

    lector = PdfReader(str(archivo))
    return lector, len(lector.pages)


def _grande(cfg: Config, archivo: Path, paginas: int) -> bool:
    return paginas > cfg.conversion.pdf_paginas or archivo.stat().st_size > cfg.conversion.archivo_mb * 2**20


def trozo_pdf(cfg: Config, lector, a: int, b: int, tmp: Path, nombre: str) -> tuple[str | None, str]:
    """Convierte las páginas [a, b) (base 0). Si el corte pesa más de `partes_mb`, lo parte en dos.
    Las marcas de página de docintake se corrigen a la numeración real del documento."""
    from pypdf import PdfWriter

    esc = PdfWriter()
    for pg in lector.pages[a:b]:
        esc.add_page(pg)
    corte = Path(tmp) / f"p{a}-{b}.pdf"
    with open(corte, "wb") as f:
        esc.write(f)
    if corte.stat().st_size > cfg.conversion.partes_mb * 2**20 and b - a > 1:
        corte.unlink()
        m = (a + b) // 2
        t1, e1 = trozo_pdf(cfg, lector, a, m, tmp, nombre)
        t2, e2 = trozo_pdf(cfg, lector, m, b, tmp, nombre)
        texto = "\n".join(t for t in (t1, t2) if t)
        return (texto or None), (e1 if t1 is None else e2)
    try:
        r = convertir(corte, nombre, limites=limites(cfg))
    finally:
        corte.unlink(missing_ok=True)
    if r.estado not in TEXTO_OK:
        return None, r.estado
    return PAGINA.sub(lambda m: f"<!-- docintake: pagina={int(m.group(1)) + a} -->", r.markdown), r.estado


def _por_partes(cfg: Config, lector, n: int, nombre: str) -> Conversion:
    partes, malos = [MARCA_PARTES, ""], 0
    paso = cfg.conversion.partes_paginas
    with tempfile.TemporaryDirectory(prefix="biblioteca-") as tmp:
        for a in range(0, n, paso):
            b = min(n, a + paso)
            try:
                texto, estado = trozo_pdf(cfg, lector, a, b, Path(tmp), nombre)
            except Exception as e:  # noqa: BLE001  (un corte dañado no detiene el resto)
                texto, estado = None, f"error: {type(e).__name__}"
            partes += [f"<!-- páginas {a + 1}–{b} (numeración real) -->", "", texto or f"[sin texto: {estado}]", ""]
            malos += texto is None
    if malos == len(range(0, n, paso)):
        return Conversion("", "requiere_ocr", n)
    return Conversion("\n".join(partes), "parcial" if malos else "ok", n)


def a_markdown(cfg: Config, archivo: Path) -> Conversion:
    """Markdown de un archivo. Un PDF que supera los topes de la configuración va por partes."""
    archivo = Path(archivo)
    paginas = None
    if archivo.suffix.lower() == ".pdf":
        try:
            lector, paginas = _abrir_pdf(archivo)
        except Exception as e:  # noqa: BLE001  (PDF dañado: se informa, no se detiene)
            return Conversion("", f"no_abre: {type(e).__name__}", None)
        if _grande(cfg, archivo, paginas):
            return _por_partes(cfg, lector, paginas, archivo.name)
    r = convertir(archivo, archivo.name, limites=limites(cfg))
    texto = r.markdown if r.estado in TEXTO_OK else ""
    return Conversion(texto, r.estado, r.procedencia.paginas or paginas)


def documentos(cfg: Config) -> list[str]:
    """Rutas relativas (con `/`) de los documentos de la biblioteca, por extensión."""
    salida = []
    for p in cfg.originales.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in cfg.extensiones:
            continue
        if p.parent == cfg.originales and _PROPIOS.match(p.name):
            continue
        salida.append(rel_posix(p, cfg.originales))
    return sorted(salida)


def _uno(cfg: Config, rel: str) -> dict:
    archivo = existente(cfg.originales / rel)
    if archivo.suffix.lower() == ".pdf":
        # docintake trunca un PDF largo en vez de rechazarlo: aquí se rechaza para que `partes` lo haga entero
        try:
            _, paginas = _abrir_pdf(archivo)
        except Exception:  # noqa: BLE001  (docintake dirá qué le pasa)
            paginas = 0
        if _grande(cfg, archivo, paginas):
            return {"estado": "rechazado", "avisos": [f"paginas:{paginas}"], "md": None}
    try:
        r = convertir(archivo, Path(rel).name, limites=limites(cfg))
    except Exception as e:  # noqa: BLE001
        return {"estado": "error", "avisos": [type(e).__name__], "md": None}
    res = {"estado": r.estado, "avisos": list(r.avisos), "md": None}
    if r.estado in TEXTO_OK and r.markdown:
        destino = ruta_md(cfg, rel)
        if destino.exists():
            res["avisos"].append("md_existente_no_se_toca")
        else:
            escribir_atomico(destino, r.markdown)
        res["md"] = rel + ".md"
    return res


def avance(cfg: Config) -> dict[str, dict]:
    hechos: dict[str, dict] = {}
    for d in leer_jsonl(cfg.texto / "avance.jsonl"):
        if isinstance(d.get("ruta"), str) and isinstance(d.get("r"), dict):
            hechos[d["ruta"]] = d["r"]
    return hechos


def convertir_biblioteca(cfg: Config, procesos: int | None = None) -> Counter[str]:
    """Convierte cada documento pendiente. Reanudable; escribe el manifiesto al final."""
    cfg.texto.mkdir(parents=True, exist_ok=True)
    hechos = avance(cfg)
    todos = documentos(cfg)
    pendientes = [r for r in todos if r not in hechos]
    # lo que está por revisar va primero: es lo que se identifica con el texto
    pendientes.sort(key=lambda r: (not r.startswith(cfg.revisar + "/"), r))
    print(f"documentos: {len(todos)} | pendientes: {len(pendientes)}", flush=True)
    t0 = time.time()
    # docintake aísla cada conversión en su propio proceso: los hilos bastan para trabajar en paralelo
    with ThreadPoolExecutor(procesos or cfg.conversion.procesos) as ex:
        futuros = {ex.submit(_uno, cfg, rel): rel for rel in pendientes}
        for i, f in enumerate(as_completed(futuros), 1):
            rel = futuros[f]
            res = f.result()
            hechos[rel] = res
            anexar_jsonl(cfg.texto / "avance.jsonl", {"ruta": rel, "r": res})
            if i % 50 == 0:
                print(f"{i}/{len(pendientes)} {time.time() - t0:.0f} s", flush=True)
    vivos = set(todos)
    try:
        from importlib.metadata import version

        version_docintake = version("docintake")
    except Exception:  # noqa: BLE001
        version_docintake = "?"
    manifiesto = {"docintake": version_docintake, "archivos": {k: v for k, v in hechos.items() if k in vivos}}
    escribir_atomico(cfg.texto / "manifiesto.json", json.dumps(manifiesto, ensure_ascii=False, indent=1))
    estados = Counter(v.get("estado", "?") for v in manifiesto["archivos"].values())
    print(f"listo en {time.time() - t0:.0f} s: " + ", ".join(f"{k} {n}" for k, n in sorted(estados.items())))
    return estados


def _pendientes_partes(cfg: Config) -> list[str]:
    hechos = avance(cfg)
    partes = {d.get("ruta") for d in leer_jsonl(cfg.texto / "avance_partes.jsonl")}
    salida = []
    for rel, r in sorted(hechos.items()):
        if not rel.lower().endswith(".pdf") or r.get("estado") != "rechazado" or rel in partes:
            continue
        if not existente(cfg.originales / rel).exists() or ruta_md(cfg, rel).exists():
            continue  # nunca se toca un Markdown existente
        salida.append(rel)
    return salida


def convertir_por_partes(cfg: Config, *, solo: str | None = None) -> int:
    """Convierte por partes los PDF que docintake rechazó por tamaño. Devuelve cuántos escribió."""
    pendientes = [r for r in _pendientes_partes(cfg) if not solo or solo in r]
    print(f"PDF por partes: {len(pendientes)}", flush=True)
    hechos = 0
    for rel in pendientes:
        t0 = time.time()
        try:
            lector, n = _abrir_pdf(existente(cfg.originales / rel))
            c = _por_partes(cfg, lector, n, Path(rel).name)
        except Exception as e:  # noqa: BLE001
            c = Conversion("", f"no_abre: {type(e).__name__}", None)
        res = {"estado": c.estado, "paginas": c.paginas, "md": None, "s": round(time.time() - t0)}
        destino = ruta_md(cfg, rel)
        if c.texto and not destino.exists():
            escribir_atomico(destino, c.texto)
            res["md"] = rel + ".md"
            hechos += 1
        anexar_jsonl(cfg.texto / "avance_partes.jsonl", {"ruta": rel, "r": res})
        print(f"{c.estado} | {c.paginas} págs. | {rel}", flush=True)
    return hechos


def _args_convertir(p) -> None:
    p.add_argument("--procesos", type=int, default=None, help="conversiones en paralelo")


@cli.subcomando("convertir", "convierte los originales a Markdown (espejo en texto/), reanudable", _args_convertir)
def _cmd_convertir(cfg: Config, args) -> int:
    estados = convertir_biblioteca(cfg, args.procesos)
    return 1 if estados.get("error") else 0


def _args_partes(p) -> None:
    p.add_argument("--solo", default=None, help="solo las rutas que contienen este texto")


@cli.subcomando("partes", "convierte por partes los PDF que superan los topes (sin OCR)", _args_partes)
def _cmd_partes(cfg: Config, args) -> int:
    convertir_por_partes(cfg, solo=args.solo)
    return 0
