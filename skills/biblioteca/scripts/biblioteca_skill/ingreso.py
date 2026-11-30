"""Ingreso de documentos nuevos en dos pasos (`revisar` y `ejecutar`) e informe de duplicados (`duplicados`).

`revisar` no mueve nada: detecta duplicados, convierte una copia a Markdown y deja un `plan.csv` para
completar. `ejecutar` mueve solo las filas con destino válido, nunca sobrescribe y lo anota todo.
"""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path, PurePosixPath

from biblioteca_skill import cli
from biblioteca_skill.comun import (
    ahora,
    anexar_jsonl,
    escribir_atomico,
    escribir_csv,
    existente,
    leer_csv,
    leer_jsonl,
    nfc,
    ocupado,
    rel_posix,
    ruta_md,
    sha256,
)
from biblioteca_skill.config import Config
from biblioteca_skill.conversion import a_markdown

CAMPOS_PLAN = ["origen", "destino", "nota"]
CAMPOS_REGISTRO = ["fecha", "origen", "destino", "resultado"]
_PROHIBIDOS = re.compile(r'[\\:*?"<>|\x00-\x1f\x7f]')


def _por_tamano(cfg: Config) -> dict[int, list[Path]]:
    tamanos: dict[int, list[Path]] = defaultdict(list)
    for q in cfg.originales.rglob("*"):
        if q.is_file():
            tamanos[q.stat().st_size].append(q)
    return tamanos


def _cabeza(texto: str) -> str:
    lineas = (x.strip() for x in texto.splitlines())
    return " | ".join(x for x in lineas if x and not x.startswith("<!--") and "[sin texto" not in x)[:400]


def revisar(cfg: Config, trabajo: Path, entradas: list[Path]) -> list[dict]:
    """Prepara el ingreso sin mover nada. Lanza `ErrorUso` (código 2) si falta alguna entrada."""
    # rutas absolutas: `ejecutar` puede correr desde otra carpeta
    entradas = [existente(Path(e)).absolute() for e in entradas]
    faltan = [str(e) for e in entradas if not e.exists()]
    if faltan:
        raise cli.ErrorUso("no existen (revisa las rutas o las tildes; prueba con la carpeta):\n  " + "\n  ".join(faltan))
    archivos: list[Path] = []
    for e in entradas:
        archivos += sorted(x for x in e.rglob("*") if x.is_file()) if e.is_dir() else [e]
    trabajo = Path(trabajo).absolute()
    (trabajo / "orig").mkdir(parents=True, exist_ok=True)
    (trabajo / "md").mkdir(parents=True, exist_ok=True)
    previas = {d["origen"]: d for d in leer_jsonl(trabajo / "revision.jsonl")}
    tamanos = _por_tamano(cfg)
    en_este: dict[str, Path] = {}
    filas = []
    for p in archivos:
        if p.suffix.lower() not in cfg.extensiones:
            print(f"omitido (no es documento): {p}")
            continue
        h = sha256(p)
        dup = next((q for q in tamanos.get(p.stat().st_size, []) if sha256(q) == h), None)
        if dup is not None:
            rel = rel_posix(dup, cfg.originales)
            print(f"DUPLICADO de {rel}  <-  {p}")
            filas.append({"origen": str(p), "destino": "", "nota": f"duplicado de {rel}"})
            continue
        if h in en_este:
            print(f"DUPLICADO de {en_este[h]} (en este ingreso)  <-  {p}")
            filas.append({"origen": str(p), "destino": "", "nota": f"duplicado de {en_este[h]} (en este ingreso)"})
            continue
        en_este[h] = p
        previa = previas.get(str(p))
        if previa and previa.get("sha256") == h and Path(previa["md"]).exists():
            texto = Path(previa["md"]).read_text(encoding="utf-8")
            estado, paginas = previa["estado"], previa.get("paginas")
        else:
            copia = trabajo / "orig" / nfc(p.name)
            n = 1
            while copia.exists():
                copia = trabajo / "orig" / f"{Path(nfc(p.name)).stem} ({n}){p.suffix}"
                n += 1
            shutil.copyfile(p, copia)
            c = a_markdown(cfg, copia)
            texto, estado, paginas = c.texto, c.estado, c.paginas
            md = trabajo / "md" / (copia.name + ".md")
            escribir_atomico(md, texto)
            anexar_jsonl(trabajo / "revision.jsonl", {"origen": str(p), "sha256": h, "copia": str(copia),
                                                      "md": str(md), "estado": estado, "paginas": paginas})  # fmt: skip
        print(f"\n== {p.name}  [{estado}, {paginas or '?'} págs., {len(texto)} car.]\n   {_cabeza(texto)}")
        filas.append({"origen": str(p), "destino": "", "nota": f"{estado}; {len(texto)} car."})
    escribir_csv(cfg, trabajo / "plan.csv", CAMPOS_PLAN, filas)
    print(f"\nPlan para completar (columna destino, relativa a originales, con /): {trabajo / 'plan.csv'}")
    return filas


def validar_destino(cfg: Config, destino: str) -> str | None:
    """Motivo por el que `destino` no sirve, o None si es válido."""
    d = destino.replace("\\", "/").strip()
    if d.startswith("/") or re.match(r"^[A-Za-z]:", d):
        return "ruta absoluta"
    partes = PurePosixPath(d).parts
    if not partes or any(p in ("", ".", "..") for p in partes):
        return "ruta con .. o vacía"
    if partes[0] not in cfg.carpetas:
        return f"la carpeta {partes[0]!r} no está en la taxonomía"
    if len(partes) < 2:
        return "falta el nombre del archivo"
    if any(_PROHIBIDOS.search(p) or p != p.strip() or p.endswith(".") for p in partes):
        return 'caracteres prohibidos (\\ : * ? " < > |) o espacios o puntos al borde'
    if len(partes[-1]) > cfg.max_nombre:
        return f"el nombre supera {cfg.max_nombre} caracteres"
    return None


def _texto_suficiente(t: str) -> bool:
    return len(t.strip()) > 200 and t.count("[sin texto") * 200 < len(t) / 50


def ejecutar(cfg: Config, trabajo: Path) -> list[dict]:
    trabajo = Path(trabajo)
    plan_csv = trabajo / "plan.csv"
    if not plan_csv.exists():
        raise cli.ErrorUso(f"no existe {plan_csv}; primero usa revisar")
    revision = {d["origen"]: d for d in leer_jsonl(trabajo / "revision.jsonl")}
    plan = [x for x in leer_csv(cfg, plan_csv) if (x.get("destino") or "").strip()]
    ocr, fichas, registro = [], [], []
    for x in plan:
        origen = existente(Path(x["origen"]))
        rel = nfc(x["destino"].strip().replace("\\", "/"))
        motivo = validar_destino(cfg, rel)
        destino = cfg.originales / rel
        if motivo:
            res = f"destino inválido: {motivo}"
        elif not origen.exists():
            res = "no existe el origen"
        elif ocupado(destino):
            res = "destino ocupado (no se sobrescribe)"
        else:
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origen), str(destino))
            res = "movido"
            rev = revision.get(x["origen"], {})
            md = Path(rev["md"]) if rev.get("md") else None
            texto = md.read_text(encoding="utf-8") if md and md.exists() else ""
            con_texto = _texto_suficiente(texto)
            espejo = ruta_md(cfg, rel)
            if con_texto and not espejo.exists():
                escribir_atomico(espejo, texto)
            elif not con_texto and destino.suffix.lower() == ".pdf":
                ocr.append(rel)
            estado = rev.get("estado", "")
            if not con_texto and estado in ("ok", "parcial"):
                estado = "requiere_ocr"
            anexar_jsonl(cfg.texto / "avance.jsonl", {"ruta": rel, "r": {"estado": estado or "?", "avisos": [],
                                                                         "md": rel + ".md" if con_texto else None}})  # fmt: skip
            fichas.append(rel)
        registro.append({"fecha": ahora(), "origen": x["origen"], "destino": rel, "resultado": res})
        print(f"{res} | {rel}")
    if registro:
        escribir_csv(cfg, cfg.registros / "registro_ingresos.csv", CAMPOS_REGISTRO, registro, anexar=True)
    (trabajo / "ocr.txt").write_text("".join(r + "\n" for r in ocr), encoding="utf-8")
    (trabajo / "fichas.txt").write_text("".join(r + "\n" for r in fichas), encoding="utf-8")
    print(f"movidos: {len(fichas)} | a OCR: {len(ocr)} -> {trabajo / 'ocr.txt'} | fichas: {trabajo / 'fichas.txt'}")
    return registro


def informe_duplicados(cfg: Config) -> Path:
    """`registros/duplicados.csv` con los grupos de copias exactas. Solo lee: nada se borra."""
    filas = []
    for _, grupo in sorted(_por_tamano(cfg).items()):
        if len(grupo) < 2:
            continue
        por_hash: dict[str, list[Path]] = defaultdict(list)
        for q in grupo:
            por_hash[sha256(q)].append(q)
        for h, copias in sorted(por_hash.items()):
            if len(copias) > 1:
                for q in sorted(copias):
                    filas.append({"sha256": h, "ruta": rel_posix(q, cfg.originales), "ejemplares": len(copias)})
    salida = cfg.registros / "duplicados.csv"
    escribir_csv(cfg, salida, ["sha256", "ruta", "ejemplares"], filas)
    print(f"grupos de duplicados: {len({f['sha256'] for f in filas})} | archivos: {len(filas)} -> {salida}")
    print("Nada se borró: decide tú qué copia conservar.")
    return salida


def _args_revisar(p) -> None:
    p.add_argument("trabajo", help="carpeta de trabajo nueva (fuera de la biblioteca)")
    p.add_argument("entradas", nargs="+", help="archivos o carpetas a ingresar")


@cli.subcomando("revisar", "paso 1 del ingreso: duplicados, Markdown y plan.csv (no mueve nada)", _args_revisar)
def _cmd_revisar(cfg: Config, args) -> int:
    revisar(cfg, Path(args.trabajo), [Path(e) for e in args.entradas])
    return 0


def _args_ejecutar(p) -> None:
    p.add_argument("trabajo", help="la carpeta de trabajo de revisar, con plan.csv completado")


@cli.subcomando("ejecutar", "paso 2 del ingreso: mueve según plan.csv, sin sobrescribir", _args_ejecutar)
def _cmd_ejecutar(cfg: Config, args) -> int:
    filas = ejecutar(cfg, Path(args.trabajo))
    return 1 if any(f["resultado"] != "movido" for f in filas) else 0


@cli.subcomando("duplicados", "informe de copias exactas en registros/duplicados.csv (no borra)")
def _cmd_duplicados(cfg: Config, args) -> int:
    informe_duplicados(cfg)
    return 0
