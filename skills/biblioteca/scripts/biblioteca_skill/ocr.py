"""OCR por lotes de páginas (`ocr`) y reparación de los tramos que quedaron sin texto (`ocr-reparar`).

Usa `ocrmypdf` (con Tesseract) sobre cortes temporales: los originales nunca se tocan. Un Markdown se
reemplaza solo si lo escribió esta skill (trae su marca) y después de respaldarlo; uno sin marca nunca.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from docintake import convertir

from biblioteca_skill import cli
from biblioteca_skill.comun import anexar_jsonl, escribir_atomico, existente, leer_jsonl, respaldar, ruta_md
from biblioteca_skill.config import Config
from biblioteca_skill.conversion import MARCA_PARTES, TEXTO_OK, avance, limites

MARCA_LOTES = "<!-- biblioteca: OCR por lotes -->"
SIN_TEXTO = "[sin texto: {motivo}]"
SUBLOTE = 5
# «<!-- páginas 26–50 -->» o «<!-- páginas 26–50 (numeración real) -->», línea vacía y «[sin texto: motivo]»
FALLA = re.compile(r"(<!-- páginas (\d+)–(\d+)[^>]*-->[ \t]*\n)\s*\[sin texto:[^\]\n]*\]")

INSTALAR = (
    "ocrmypdf no está instalado. Instálalo con Tesseract y los idiomas que uses: "
    "Linux: apt install tesseract-ocr tesseract-ocr-spa ocrmypdf; macOS: brew install tesseract tesseract-lang "
    "ocrmypdf; Windows: el instalador de OCR de docintake o winget, y luego pip install ocrmypdf. "
    "Comprueba con: biblioteca.py doctor"
)


def comando_ocrmypdf() -> list[str] | None:
    """`ocrmypdf` del PATH o, si se puede importar, `python -m ocrmypdf`. Sin rutas fijas."""
    ruta = shutil.which("ocrmypdf")
    if ruta:
        return [ruta]
    if importlib.util.find_spec("ocrmypdf") is not None:
        return [sys.executable, "-m", "ocrmypdf"]
    return None


def _correr(cmd: list[str], segundos: int) -> str | None:
    """Corre ocrmypdf. Devuelve None si terminó bien, o el motivo del fallo: código de salida y última
    línea de su error (mensajes de la herramienta, no texto del documento)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=segundos,
                           stdin=subprocess.DEVNULL, check=False)  # fmt: skip
    except subprocess.TimeoutExpired:
        return f"ocrmypdf: superó {segundos} s"
    except (OSError, subprocess.SubprocessError) as e:
        return f"ocrmypdf: {type(e).__name__}"
    if r.returncode == 0:
        return None
    lineas = [x.strip() for x in (r.stderr or "").splitlines() if x.strip()]
    return f"ocrmypdf {r.returncode}" + (f": {lineas[-1][:200]}" if lineas else "")


def _corte(lector, a: int, b: int, destino: Path) -> Path:
    from pypdf import PdfWriter

    esc = PdfWriter()
    for pg in lector.pages[a:b]:
        esc.add_page(pg)
    with open(destino, "wb") as f:
        esc.write(f)
    return destino


def _propio(texto: str) -> bool:
    return texto.startswith((MARCA_LOTES, MARCA_PARTES))


def _completo(md: Path) -> bool:
    if not md.exists():
        return False
    texto = md.read_text(encoding="utf-8", errors="replace")
    return not (_propio(texto) and "[sin texto" in texto)


def pendientes(cfg: Config) -> list[str]:
    """PDF que la conversión dejó sin texto (`requiere_ocr`) o sin convertir por tamaño (`rechazado`)."""
    estados = avance(cfg)
    for d in leer_jsonl(cfg.texto / "avance_partes.jsonl"):
        if isinstance(d.get("r"), dict) and d["r"].get("estado") == "requiere_ocr":
            estados[d["ruta"]] = d["r"]
    return sorted(
        rel for rel, r in estados.items()
        if rel.lower().endswith(".pdf") and r.get("estado") in ("requiere_ocr", "rechazado")
        and existente(cfg.originales / rel).exists() and not _completo(ruta_md(cfg, rel))
    )  # fmt: skip


def _lote(cfg: Config, cmd: list[str], lector, a: int, b: int, tmp: Path, nombre: str) -> tuple[str | None, str]:
    corte = _corte(lector, a, b, tmp / f"c{a}.pdf")
    salida = tmp / f"o{a}.pdf"
    fallo = _correr([*cmd, "--force-ocr", "-l", cfg.ocr.idiomas, "--output-type", "pdf", str(corte), str(salida)],
                    3600)  # fmt: skip
    corte.unlink(missing_ok=True)
    if not salida.exists():
        return None, fallo or "ocr_fallo: ocrmypdf no dejó el PDF de salida"
    try:
        r = convertir(salida, nombre, limites=limites(cfg))
    finally:
        salida.unlink(missing_ok=True)
    if r.estado in TEXTO_OK and r.markdown:
        return r.markdown, r.estado
    # ocrmypdf terminó, pero docintake no ve texto suficiente (p. ej. menos de 20 caracteres por página)
    return None, r.estado + (f" ({', '.join(r.avisos)})" if r.avisos else "")


def ocr_por_lotes(cfg: Config, rutas: list[str] | None = None, *, lote: int | None = None) -> int:
    """OCR completo por lotes de páginas. Devuelve cuántos Markdown escribió."""
    cmd = comando_ocrmypdf()
    if cmd is None:
        print(INSTALAR)
        return 0
    from pypdf import PdfReader

    lote = lote or cfg.ocr.lote_paginas
    lista = pendientes(cfg) if rutas is None else [r for r in rutas if r]
    print(f"PDF a OCR: {len(lista)}", flush=True)
    hechos = 0
    for rel in lista:
        original = existente(cfg.originales / rel)
        md = ruta_md(cfg, rel)
        if not original.exists() or original.suffix.lower() != ".pdf":
            print(f"omitido (no es un PDF de la biblioteca): {rel}")
            continue
        if md.exists():
            texto = md.read_text(encoding="utf-8", errors="replace")
            if not _propio(texto):
                print(f"omitido (su Markdown no lo escribió esta skill; no se reemplaza): {rel}")
                continue
            if _completo(md):
                continue
        t0 = time.time()
        try:
            lector = PdfReader(str(original))
            n = len(lector.pages)
        except Exception as e:  # noqa: BLE001
            anexar_jsonl(cfg.texto / "avance_ocr.jsonl", {"ruta": rel, "r": {"estado": f"no_abre: {type(e).__name__}"}})
            continue
        partes, malos, motivos = [MARCA_LOTES, ""], 0, []
        with tempfile.TemporaryDirectory(prefix="biblioteca-ocr-") as tmp:
            for a in range(0, n, lote):
                b = min(n, a + lote)
                texto, estado = _lote(cfg, cmd, lector, a, b, Path(tmp), original.name)
                partes += [f"<!-- páginas {a + 1}–{b} -->", "", texto or SIN_TEXTO.format(motivo=estado), ""]
                if texto is None:
                    malos += 1
                    motivos.append(f"páginas {a + 1}–{b}: {estado}")
        res = {"estado": "ok" if not malos else "parcial", "paginas": n, "lotes_sin_texto": malos,
               "motivos": motivos, "s": round(time.time() - t0), "md": None}  # fmt: skip
        for m in motivos:
            print(f"  sin texto | {m}", flush=True)
        if malos < len(range(0, n, lote)):
            if md.exists():
                respaldar(cfg, md)
            escribir_atomico(md, "\n".join(partes))
            res["md"] = rel + ".md"
            hechos += 1
        else:
            res["estado"] = "sin_texto"
        anexar_jsonl(cfg.texto / "avance_ocr.jsonl", {"ruta": rel, "r": res})
        print(f"{res['estado']} | {n} págs. | {res['s']} s | {rel}", flush=True)
    return hechos


def _texto_tramo(cfg: Config, cmd: list[str], lector, a: int, b: int, tmp: Path) -> tuple[str, int]:
    """Texto OCR de las páginas a..b (base 1, inclusivas), en sublotes, con una marca por página."""
    salida, malas = [], 0
    for s in range(a - 1, b, SUBLOTE):
        e = min(b, s + SUBLOTE)
        corte = _corte(lector, s, e, tmp / f"r{s}.pdf")
        txt = tmp / f"r{s}.txt"
        _correr([*cmd, "--force-ocr", "-l", cfg.ocr.idiomas, "--output-type", "none", "--sidecar", str(txt),
                 str(corte), "-"], 1800)  # fmt: skip
        corte.unlink(missing_ok=True)
        t = txt.read_text(encoding="utf-8", errors="replace") if txt.exists() else ""
        txt.unlink(missing_ok=True)
        if not t.strip():
            malas += 1
            salida.append(f"<!-- páginas {s + 1}–{e} -->\n\n" + SIN_TEXTO.format(motivo="ocr_fallo"))
            continue
        for i, pagina in enumerate(t.split("\f")):  # ocrmypdf separa las páginas con un salto de página
            if s + i < e and pagina.strip():
                salida.append(f"<!-- docintake: pagina={s + i + 1} -->\n{pagina.strip()}")
    return "\n\n".join(salida), malas


def reparar(cfg: Config, rutas: list[str]) -> int:
    """Rehace solo los tramos `[sin texto: …]` de cada Markdown, después de respaldarlo."""
    cmd = comando_ocrmypdf()
    if cmd is None:
        print(INSTALAR)
        return 0
    from pypdf import PdfReader

    hechos = 0
    for rel in (r.strip() for r in rutas if r.strip()):
        md = ruta_md(cfg, rel)
        original = existente(cfg.originales / rel)
        if not md.exists() or not original.exists():
            print(f"omitido (falta el original o su Markdown): {rel}")
            continue
        texto = md.read_text(encoding="utf-8")
        tramos = [(int(m.group(2)), int(m.group(3))) for m in FALLA.finditer(texto)]
        if not tramos:
            print(f"sin tramos fallidos: {rel}")
            continue
        t0, lector, malas = time.time(), PdfReader(str(original)), 0
        nuevos = {}
        with tempfile.TemporaryDirectory(prefix="biblioteca-ocr-") as tmp:
            for a, b in tramos:
                nuevos[(a, b)], m = _texto_tramo(cfg, cmd, lector, a, b, Path(tmp))
                malas += m
        respaldar(cfg, md)
        texto = FALLA.sub(lambda m: m.group(1) + "\n" + nuevos[(int(m.group(2)), int(m.group(3)))], texto)
        escribir_atomico(md, texto)
        hechos += 1
        res = {"ruta": rel, "tramos": len(tramos), "sublotes_sin_texto": malas, "s": round(time.time() - t0)}
        anexar_jsonl(cfg.texto / "avance_ocr_reparar.jsonl", res)
        print(f"reparado | {len(tramos)} tramos | {malas} sublotes sin texto | {rel}", flush=True)
    return hechos


def _leer_lista(ruta: str | None) -> list[str] | None:
    if not ruta:
        return None
    p = existente(Path(ruta))
    if not p.exists():
        raise cli.ErrorUso(f"no existe la lista {ruta}")
    return [x.strip().replace("\\", "/") for x in p.read_text(encoding="utf-8-sig").splitlines() if x.strip()]


def _args_ocr(p) -> None:
    p.add_argument("--rutas", default=None, help="archivo con rutas relativas a originales, una por línea")
    p.add_argument("--lote", type=int, default=None, help="páginas por lote (por defecto, [ocr] lote_paginas)")


@cli.subcomando("ocr", "OCR por lotes de los PDF escaneados o demasiado grandes", _args_ocr)
def _cmd_ocr(cfg: Config, args) -> int:
    if comando_ocrmypdf() is None:
        raise cli.ErrorUso(INSTALAR)
    ocr_por_lotes(cfg, _leer_lista(args.rutas), lote=args.lote)
    return 0


def _args_reparar(p) -> None:
    p.add_argument("--rutas", required=True, help="archivo con rutas relativas a originales, una por línea")


@cli.subcomando("ocr-reparar", "rehace con OCR solo los tramos [sin texto] de un Markdown", _args_reparar)
def _cmd_reparar(cfg: Config, args) -> int:
    if comando_ocrmypdf() is None:
        raise cli.ErrorUso(INSTALAR)
    reparar(cfg, _leer_lista(args.rutas) or [])
    return 0
