"""`indice`: une las fichas, propone el plan de reclasificación y escribe el índice.

No mueve ni renombra nada. Escribe `registros/fichas_unidas.jsonl`, `registros/plan_reclasificacion.csv`
(con `aprobado` siempre vacío: lo marca el usuario) y, en la carpeta del índice, `INDICE.md`,
`INDICE_<carpeta>.md` e `indice.csv`.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from biblioteca_skill import cli
from biblioteca_skill.comun import (
    escribir_atomico,
    escribir_csv,
    existente,
    leer_csv,
    leer_jsonl,
    limpiar_nombre,
    ocupado,
    ruta_md,
)
from biblioteca_skill.config import Config
from biblioteca_skill.conversion import documentos
from biblioteca_skill.fichas import validar_ficha
from biblioteca_skill.perfil import Perfil, reconocer_codigo

CAMPOS_PLAN = ["numero", "unidad", "tipo", "docs", "destino", "motivo", "confianza", "citada", "aprobado"]
CAMPOS_INDICE = ["ruta", "carpeta", "titulo", "tipo", "codigo", "organismo", "anio", "disciplina", "idioma",
                 "vigencia", "resumen", "confianza", "con_texto", "origen"]  # fmt: skip
SUFIJO = "(descomprimido)"
ACUERDO = 0.7
_TEXTOS = {".md", ".txt", ".csv", ".tex", ".html", ".htm", ".json", ".yml", ".yaml", ".rst"}


# --- fichas ---


def traslados(cfg: Config) -> list[tuple[str, str]]:
    """(unidad, destino) de lo movido según el registro de reclasificación vigente."""
    p = cfg.registros / "registro_reclasificacion.csv"
    if not p.exists():
        return []
    return [(x["unidad"], x["destino"]) for x in leer_csv(cfg, p) if x.get("resultado") == "movido"]


def nueva_ruta(rel: str, movidos: list[tuple[str, str]]) -> str:
    for a, b in movidos:
        if rel == a or rel.startswith(a + "/"):
            return b + rel[len(a):]
    return rel


def unir_fichas(cfg: Config) -> dict[str, dict]:
    """Fichas `ok` de `fichas*.jsonl` (en orden alfabético) y al final `fichas_manual.jsonl`, que manda."""
    archivos = sorted(p for p in cfg.registros.glob("fichas*.jsonl")
                      if p.name not in ("fichas_manual.jsonl", "fichas_unidas.jsonl"))  # fmt: skip
    archivos.append(cfg.registros / "fichas_manual.jsonl")
    movidos = traslados(cfg)
    unidas: dict[str, dict] = {}
    for archivo in archivos:
        manual = archivo.name == "fichas_manual.jsonl"
        for d in leer_jsonl(archivo):
            rel = d.get("ruta")
            if not isinstance(rel, str) or d.get("estado", "ok" if manual else "") != "ok":
                continue
            rel = nueva_ruta(rel.replace("\\", "/"), movidos)
            f = validar_ficha(cfg, d)  # también las manuales: el contenido es dato
            f.update({"ruta": rel, "estado": "ok", "md": bool(d.get("md")),
                      "origen": "manual" if manual else str(d.get("origen") or "clasificador")})  # fmt: skip
            unidas[rel] = f
    unidas = {r: f for r, f in unidas.items() if existente(cfg.originales / r).exists()}

    escribir_atomico(cfg.registros / "fichas_unidas.jsonl",
                     "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in unidas.values()))  # fmt: skip
    return unidas


# --- plan ---


def _palabras(s: str) -> set[str]:

    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{3,}", s))


def nombre_pobre(stem: str, titulo: str, perfil: Perfil | None = None) -> bool:
    """El nombre no dice qué es el documento: corto, genérico, solo un código, o sin palabras del título."""
    if len(stem) < 12 or re.match(r"(?i)(copia de|copy of|doc\d|scan|img|documento\d|\d+$)", stem):
        return True
    if perfil is not None and reconocer_codigo(perfil, stem):
        resto = stem
        for regla in perfil.codigos:
            resto = regla.patron.sub(" ", resto)
        return not {w for w in _palabras(resto) if not w.isdigit()}
    pt = _palabras(titulo)
    return bool(pt) and not (_palabras(stem) & pt)


def unidad(cfg: Config, rel: str) -> str:
    """La carpeta `(descomprimido)` más externa que contiene `rel` (un programa o curso no se desarma), o `rel`."""
    partes = rel.split("/")
    for i, p in enumerate(partes[:-1]):
        if p.endswith(SUFIJO):
            return "/".join(partes[: i + 1])
    return rel


def subcarpeta(cfg: Config, ficha: dict, carpeta: str) -> str:
    campo = cfg.subcarpeta_por.get(carpeta)
    if not campo:
        return ""
    valor = (ficha.get(campo) or "").strip()
    if campo == "disciplina" and cfg.perfil.disciplinas and valor not in cfg.perfil.disciplinas:
        valor = ""
    return limpiar_nombre(valor, 60).replace(" ", "_") or "Otras"


def _con_extension(nombre: str, sufijo: str) -> str:
    nombre = re.sub(r"(?i)(\.[a-z0-9]{2,4})+$", "", nombre)
    return nombre + sufijo.lower()


def _nombre_nuevo(cfg: Config, rel: str, ficha: dict) -> str:
    from biblioteca_skill.perfil import nombre_propuesto

    p = PurePosixPath(rel)
    return _con_extension(nombre_propuesto(cfg.perfil, ficha, cfg.max_nombre - len(p.suffix)), p.suffix)


def _texto_citas(cfg: Config) -> str:
    """Todo el texto de las carpetas de `buscar_citas_en` (donde una ruta citada bloquea su traslado)."""
    textos = []
    for carpeta in cfg.reclasificacion.buscar_citas_en:
        for p in Path(carpeta).rglob("*"):
            if p.is_file() and p.suffix.lower() in _TEXTOS and p.stat().st_size < 20 * 2**20:
                try:
                    textos.append(p.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    continue
    return "\n".join(textos)


def _protegido(cfg: Config, rel: str) -> bool:
    return any(fnmatch.fnmatchcase(rel, pat) for pat in cfg.reclasificacion.no_renombrar)


def proponer_plan(cfg: Config, fichas: dict[str, dict]) -> list[dict]:
    revisar = cfg.revisar + "/"
    grupos: dict[str, list[dict]] = defaultdict(list)
    for rel, f in fichas.items():
        if rel.startswith(revisar):
            grupos[unidad(cfg, rel)].append(f)
    # un paquete de documentos sueltos con fichas discrepantes se reparte archivo por archivo
    for u in [u for u, xs in grupos.items() if len(xs) > 1]:
        carpeta = existente(cfg.originales / u)
        apoyo = any(p.is_file() and p.suffix.lower() not in cfg.extensiones for p in carpeta.rglob("*"))
        votos = Counter((x["carpeta"], subcarpeta(cfg, x, x["carpeta"])) for x in grupos[u]
                        if x["confianza"] in ("alta", "media"))  # fmt: skip
        if not apoyo and votos and votos.most_common(1)[0][1] < ACUERDO * len(grupos[u]):
            for x in grupos.pop(u):
                grupos[x["ruta"]].append(x)
    filas = []
    for u, xs in sorted(grupos.items()):
        es_archivo = len(xs) == 1 and xs[0]["ruta"] == u
        tipo = "archivo" if es_archivo else "carpeta"
        buenas = [x for x in xs if x["confianza"] in ("alta", "media") and x["carpeta"] in cfg.carpetas
                  and x["carpeta"] != cfg.revisar]  # fmt: skip
        if not buenas:
            filas.append({"unidad": u, "tipo": tipo, "docs": len(xs), "destino": "",
                          "motivo": f"sin ficha confiable: queda en {cfg.revisar}", "confianza": "baja"})  # fmt: skip
            continue
        carpeta = Counter(x["carpeta"] for x in buenas).most_common(1)[0][0]
        sub = Counter(subcarpeta(cfg, x, carpeta) for x in buenas if x["carpeta"] == carpeta).most_common(1)[0][0]
        nombre = PurePosixPath(u).name
        if es_archivo:
            x = xs[0]
            if x["confianza"] == "alta" and nombre_pobre(PurePosixPath(u).stem, x["titulo"], cfg.perfil):
                nombre = _nombre_nuevo(cfg, u, x) or nombre
            motivo = f"{x['tipo']}; {limpiar_nombre(x['titulo'], 70)}".strip("; ")
        else:
            nombre = nombre.replace(" " + SUFIJO, "").replace(SUFIJO, "").strip() or nombre
            motivo = f"{sum(1 for x in buenas if x['carpeta'] == carpeta)} de {len(xs)} fichas confiables apuntan a {carpeta}"
        confianza = "alta" if len(buenas) == len(xs) and all(x["confianza"] == "alta" for x in buenas) else "media"
        destino = "/".join(p for p in (carpeta, sub, nombre) if p)
        filas.append({"unidad": u, "tipo": tipo, "docs": len(xs), "destino": destino, "motivo": motivo,
                      "confianza": confianza})  # fmt: skip
    # fuera de revisar: solo se renombran archivos sueltos con ficha alta y nombre pobre
    ya_movidos = {b for _, b in traslados(cfg)}
    for rel, f in sorted(fichas.items()):
        if rel.startswith(revisar) or unidad(cfg, rel) != rel or rel in ya_movidos or f["confianza"] != "alta":
            continue
        if _protegido(cfg, rel) or any(rel.startswith(b + "/") for b in ya_movidos):
            continue
        p = PurePosixPath(rel)
        nuevo = _nombre_nuevo(cfg, rel, f)
        if nuevo and nombre_pobre(p.stem, f["titulo"], cfg.perfil) and nuevo.lower() != p.name.lower():
            filas.append({"unidad": rel, "tipo": "renombre", "docs": 1, "destino": str(p.with_name(nuevo)),
                          "motivo": f"nombre poco claro; {limpiar_nombre(f['titulo'], 70)}", "confianza": "alta"})  # fmt: skip
    # destinos repetidos u ocupados: se agrega la carpeta de origen
    vistos = Counter(x["destino"].casefold() for x in filas if x["destino"])

    for x in filas:
        if x["destino"] and (vistos[x["destino"].casefold()] > 1 or ocupado(cfg.originales / x["destino"])):
            p = PurePosixPath(x["destino"])
            origen = limpiar_nombre(PurePosixPath(x["unidad"]).parent.name, 30) or "raiz"
            x["destino"] = str(p.with_name(f"{p.stem} ({origen}){p.suffix}"))
    texto_citas = _texto_citas(cfg)
    for i, x in enumerate(filas, 1):
        x["numero"] = i
        x["citada"] = "si" if texto_citas and PurePosixPath(x["unidad"]).name in texto_citas else "no"
        x["aprobado"] = ""
    return filas


def escribir_plan(cfg: Config, filas: list[dict]) -> Path:
    destino = cfg.registros / "plan_reclasificacion.csv"
    escribir_csv(cfg, destino, CAMPOS_PLAN, filas)
    return destino


# --- índice ---


def _md_escape(s: str) -> str:
    s = " ".join(str(s or "").split())
    for c in ("\\", "|", "[", "]", "*", "_", "`"):
        s = s.replace(c, "\\" + c)
    return s


def _enlace(cfg: Config, rel: str) -> str:
    destino = os.path.relpath(cfg.originales / rel, cfg.indice).replace(os.sep, "/")
    return "<" + destino.replace("<", "%3C").replace(">", "%3E") + ">"


def _sin_formulas(fila: dict) -> dict:
    """Un campo que una hoja de cálculo leería como fórmula (= + - @) lleva un apóstrofo delante."""
    return {k: ("'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v)
            for k, v in fila.items()}  # fmt: skip


def escribir_indice(cfg: Config, fichas: dict[str, dict], vigencia: dict[str, str]) -> int:
    """Escribe indice.csv, INDICE.md e INDICE_<carpeta>.md. Los documentos sin ficha también aparecen."""
    filas = []
    for rel in sorted(set(documentos(cfg)) | set(fichas)):
        f = fichas.get(rel, {})
        filas.append({
            "ruta": rel, "carpeta": rel.split("/")[0] if "/" in rel else "", "titulo": f.get("titulo") or PurePosixPath(rel).stem,
            "tipo": f.get("tipo", ""), "codigo": f.get("codigo", ""), "organismo": f.get("organismo", ""),
            "anio": f.get("anio", ""), "disciplina": f.get("disciplina", ""), "idioma": f.get("idioma", ""),
            "vigencia": vigencia.get(rel, ""), "resumen": f.get("resumen", ""), "confianza": f.get("confianza", ""),
            "con_texto": "sí" if ruta_md(cfg, rel).exists() else "no", "origen": f.get("origen", ""),
        })  # fmt: skip
    cfg.indice.mkdir(parents=True, exist_ok=True)
    escribir_csv(cfg, cfg.indice / "indice.csv", CAMPOS_INDICE, [_sin_formulas(x) for x in filas])
    por: dict[str, list[dict]] = defaultdict(list)
    for x in filas:
        por[x["carpeta"]].append(x)
    orden = [c for c in cfg.carpetas if por.get(c)] + sorted(c for c in por if c not in cfg.carpetas)
    cab = [f"# Índice de {_md_escape(cfg.nombre)}", "",
           f"{len(filas)} documentos. Generado por `biblioteca.py indice`: no se edita a mano. "
           "⚠ = ficha de confianza baja (revisar el documento). Para filtrar: `indice.csv` "
           f"(separador «{cfg.separador_csv}»).", "", "| Carpeta | Documentos |", "| --- | ---: |"]  # fmt: skip
    for c in orden:
        nombre = c or "(raíz)"
        cab.append(f"| [{_md_escape(nombre)}](INDICE_{c or 'raiz'}.md) | {len(por[c])} |")
    escribir_atomico(cfg.indice / "INDICE.md", "\n".join(cab) + "\n")
    for c in orden:
        xs = por[c]
        lineas = [f"# {_md_escape(c or '(raíz)')}", "", f"[← Índice](INDICE.md) · {len(xs)} documentos", ""]
        subs: dict[str, list[dict]] = defaultdict(list)
        for x in xs:
            partes = x["ruta"].split("/")
            subs[partes[1] if len(partes) > 2 else "(raíz)"].append(x)
        for s in sorted(subs):
            lineas += [f"## {_md_escape(s)}", "", "| Documento | Código | Año | Vigencia | Resumen |",
                       "| --- | --- | --- | --- | --- |"]  # fmt: skip
            for x in sorted(subs[s], key=lambda y: y["ruta"].lower()):
                marca = " ⚠" if x["confianza"] == "baja" else ""
                titulo = _md_escape(x["titulo"][:120])
                lineas.append(f"| [{titulo}]({_enlace(cfg, x['ruta'])}){marca} | {_md_escape(x['codigo'])} | "
                              f"{_md_escape(x['anio'])} | {_md_escape(x['vigencia'])} | {_md_escape(x['resumen'][:160])} |")  # fmt: skip
            lineas.append("")
        escribir_atomico(cfg.indice / f"INDICE_{c or 'raiz'}.md", "\n".join(lineas))
    return len(filas)


def todas_con_ficha(cfg: Config, fichas: dict[str, dict]) -> dict[str, dict]:
    """Cada documento de la biblioteca con su ficha, o una vacía si no tiene."""
    return {rel: fichas.get(rel, {}) for rel in sorted(set(documentos(cfg)) | set(fichas))}


@cli.subcomando("indice", "une las fichas, propone el plan de reclasificación y regenera el índice")
def _cmd(cfg: Config, args) -> int:
    fichas = unir_fichas(cfg)
    plan = proponer_plan(cfg, fichas)
    ruta_plan = escribir_plan(cfg, plan)
    from biblioteca_skill import vigencia

    vig = vigencia.cruzar(cfg, todas_con_ficha(cfg, fichas))
    n = escribir_indice(cfg, fichas, vig)
    print(f"fichas: {len(fichas)} | documentos en el índice: {n} -> {cfg.indice / 'INDICE.md'}")
    con_destino = [x for x in plan if x["destino"]]
    print(f"plan de reclasificación: {len(plan)} filas, {len(con_destino)} con destino -> {ruta_plan}")
    for x in con_destino:
        cita = " [CITADA: no se mueve]" if x["citada"] == "si" else ""
        print(f"  {x['numero']}. {x['unidad']} -> {x['destino']} ({x['confianza']}){cita}")
    if con_destino:
        print("Para ejecutar: marca aprobado = si solo en las filas aprobadas, luego `reclasificar` (simulación) "
              "y `reclasificar --ejecutar`.")  # fmt: skip
    return 0
