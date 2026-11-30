"""`reclasificar`: ejecuta solo las filas aprobadas del plan, sin sobrescribir, con registro reversible.

Sin `--ejecutar` es una simulación: no mueve nada y no escribe registro. `--revertir` deshace lo movido
en orden inverso y archiva el registro.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from biblioteca_skill import cli
from biblioteca_skill.comun import ahora, escribir_csv, existente, leer_csv, mover_sin_sobrescribir, nfc, ocupado, ruta_md
from biblioteca_skill.config import Config
from biblioteca_skill.ingreso import validar_destino

CAMPOS = ["fecha", "unidad", "tipo", "destino", "resultado", "md"]
APROBADO = ("si", "sí", "x")


def _registro(cfg: Config) -> Path:
    return cfg.registros / "registro_reclasificacion.csv"


def _limpiar_vacias(p: Path, tope: Path) -> None:
    """Quita las carpetas que quedaron vacías, sin llegar a las de primer nivel (la taxonomía)."""
    while p != tope and p.parent != tope and p.is_dir() and not any(p.iterdir()):
        p.rmdir()
        p = p.parent


def _md(cfg: Config, rel: str, tipo: str) -> Path:
    return cfg.texto / rel if tipo == "carpeta" else ruta_md(cfg, rel)


def ejecutar_plan(cfg: Config, *, real: bool, excluir: str | None = None) -> list[dict]:
    plan_csv = cfg.registros / "plan_reclasificacion.csv"
    if not plan_csv.exists():
        raise cli.ErrorUso(f"no existe {plan_csv}; primero usa indice")
    plan = [x for x in leer_csv(cfg, plan_csv)
            if (x.get("destino") or "").strip() and (x.get("aprobado") or "").strip().casefold() in APROBADO
            and (x.get("citada") or "").strip().casefold() != "si"]  # fmt: skip
    if excluir:
        plan = [x for x in plan if excluir.casefold() not in x["unidad"].casefold()]
    filas = []
    for x in plan:
        unidad, destino, tipo = nfc(x["unidad"]), nfc(x["destino"].strip().replace("\\", "/")), x.get("tipo", "")
        a, b = existente(cfg.originales / unidad), cfg.originales / destino
        motivo = validar_destino(cfg, destino)
        md = ""
        if motivo:
            res = f"destino inválido: {motivo}"
        elif not a.exists():
            res = "no existe el origen"
        elif ocupado(b):
            res = "destino ocupado (no se sobrescribe)"
        elif not real:
            res = "simulado"
            md = "existe" if _md(cfg, unidad, tipo).exists() else ""
        else:
            res = "movido" if mover_sin_sobrescribir(a, b) else "no se pudo mover"
            if res == "movido":
                _limpiar_vacias(a.parent, cfg.originales)
                ma, mb = existente(_md(cfg, unidad, tipo)), _md(cfg, destino, tipo)
                if ma.exists():
                    md = "movido" if mover_sin_sobrescribir(ma, mb) else "md ocupado (no se movió)"
                    _limpiar_vacias(ma.parent, cfg.texto)
        filas.append({"fecha": ahora(), "unidad": unidad, "tipo": tipo, "destino": destino, "resultado": res, "md": md})
    if real and filas:
        escribir_csv(cfg, _registro(cfg), CAMPOS, filas, anexar=True)
    hechos = sum(1 for f in filas if f["resultado"] in ("movido", "simulado"))
    print(f"{'movidos' if real else 'simulados'}: {hechos} de {len(plan)} aprobados")
    for f in filas:
        print(f"  {f['resultado']} | {f['unidad']} -> {f['destino']}")
    if not real and plan:
        print("simulación: nada se movió; usa --ejecutar para mover lo aprobado")
    if real and hechos:
        print("Después: indice e indexar para actualizar el índice y el buscador.")
    return filas


def revertir(cfg: Config) -> int:
    reg = _registro(cfg)
    if not reg.exists():
        raise cli.ErrorUso(f"no existe {reg}: no hay nada que revertir")
    filas = [x for x in leer_csv(cfg, reg) if x.get("resultado") == "movido"]
    n = 0
    for x in reversed(filas):
        a, b = cfg.originales / x["unidad"], existente(cfg.originales / x["destino"])
        if b.exists() and mover_sin_sobrescribir(b, a):
            n += 1
            _limpiar_vacias(b.parent, cfg.originales)
        ma, mb = _md(cfg, x["unidad"], x["tipo"]), existente(_md(cfg, x["destino"], x["tipo"]))
        if mb.exists() and mover_sin_sobrescribir(mb, ma):
            _limpiar_vacias(mb.parent, cfg.texto)
    reg.rename(reg.with_name(f"registro_reclasificacion_revertido_{datetime.now():%Y%m%d%H%M%S}.csv"))
    print(f"revertidos: {n} de {len(filas)}")
    return n


def _args(p) -> None:
    g = p.add_mutually_exclusive_group()
    g.add_argument("--ejecutar", action="store_true", help="mueve lo aprobado (sin esto, solo simula)")
    g.add_argument("--revertir", action="store_true", help="deshace lo movido, en orden inverso")
    p.add_argument("--excluir", default=None, help="deja fuera las unidades que contienen este texto")


@cli.subcomando("reclasificar", "mueve solo las filas aprobadas del plan (simulación por defecto; reversible)", _args)
def _cmd(cfg: Config, args) -> int:
    if args.revertir:
        revertir(cfg)
        return 0
    filas = ejecutar_plan(cfg, real=args.ejecutar, excluir=args.excluir)
    return 1 if any(f["resultado"] not in ("movido", "simulado") for f in filas) else 0
