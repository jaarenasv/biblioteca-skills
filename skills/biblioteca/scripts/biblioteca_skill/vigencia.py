"""`vigencia` (opcional): cruza los códigos de la biblioteca con un archivo local que llena el usuario.

Solo el mecanismo: sin listas de normas, sin scraping y sin red. Se activa con `[vigencia] activa = true`
y un perfil con `[vigencia] patron`. El archivo tiene las columnas
`codigo;edicion_vigente;reemplazada_por;fuente;revisado`. Lo que no está en él queda `POR CONFIRMAR`.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from biblioteca_skill import cli
from biblioteca_skill.comun import escribir_atomico, escribir_csv, leer_csv
from biblioteca_skill.config import Config
from biblioteca_skill.perfil import expandir_anio

CAMPOS = ["codigo", "edicion_vigente", "reemplazada_por", "fuente", "revisado"]
POR_CONFIRMAR = "POR CONFIRMAR"


def _clave(cfg: Config, texto: str) -> tuple[tuple[str, str], str] | None:
    """((número sin ceros a la izquierda, parte), año) del primer código que calza con el patrón del perfil."""
    m = cfg.perfil.vigencia_patron.search(texto or "") if cfg.perfil.vigencia_patron else None
    if not m or not (m.groupdict().get("numero") or "").strip():
        return None
    g = m.groupdict()
    return ((g["numero"].strip().lstrip("0") or "0", (g.get("parte") or "").lstrip("0")), expandir_anio(g.get("anio")))


def _tabla(cfg: Config) -> dict[tuple[str, str], dict]:
    archivo = cfg.vigencia.archivo
    if not archivo.exists():
        return {}
    tabla = {}
    for x in leer_csv(cfg, archivo):
        clave = _clave(cfg, x.get("codigo", ""))
        if clave:
            tabla[clave[0]] = x
    return tabla


def cruzar(cfg: Config, fichas: dict[str, dict]) -> dict[str, str]:
    """Estado de vigencia por ruta: `vigente`, `desactualizada (vigente: <edición>)` o `POR CONFIRMAR`."""
    if cfg.vigencia is None or cfg.perfil.vigencia_patron is None:
        return {}
    tabla = _tabla(cfg)
    salida = {}
    for rel, f in fichas.items():
        clave = _clave(cfg, f.get("codigo", "")) or _clave(cfg, PurePosixPath(rel).stem)
        if clave is None:
            continue
        anio, fila = clave[1], tabla.get(clave[0])
        if fila is None or not anio:
            salida[rel] = POR_CONFIRMAR
            continue
        vigente = expandir_anio((fila.get("edicion_vigente") or "").strip())
        reemplazo = (fila.get("reemplazada_por") or "").strip()
        if reemplazo:
            salida[rel] = f"reemplazada (por {reemplazo})"
        elif not vigente:
            salida[rel] = POR_CONFIRMAR
        elif vigente == anio:
            salida[rel] = "vigente"
        else:
            salida[rel] = f"desactualizada (vigente: {vigente})"
    return salida


def informe(cfg: Config, resultado: dict[str, str]) -> Path:
    def celda(s: str) -> str:
        return s.replace("|", "\\|")

    lineas = ["# Vigencia", "", f"Cruce con `{cfg.vigencia.archivo.name}` (lo mantiene el usuario). "
              f"{POR_CONFIRMAR} = no está en el archivo o falta la edición: verificar en la fuente oficial.", "",
              "| Documento | Estado |", "| --- | --- |"]  # fmt: skip
    lineas += [f"| {celda(r)} | {celda(e)} |" for r, e in sorted(resultado.items())]
    destino = cfg.registros / "vigencia_informe.md"
    escribir_atomico(destino, "\n".join(lineas) + "\n")
    return destino


@cli.subcomando("vigencia", "cruza los códigos con el archivo de vigencia del usuario (opcional, sin red)")
def _cmd(cfg: Config, args) -> int:
    if cfg.vigencia is None:
        print("vigencia desactivada (actívala con [vigencia] activa = true en biblioteca.toml)")
        return 0
    if cfg.perfil.vigencia_patron is None:
        print("el perfil no define [vigencia] patron: no hay códigos que cruzar")
        return 0
    if not cfg.vigencia.archivo.exists():
        escribir_csv(cfg, cfg.vigencia.archivo, CAMPOS, [])
        print(f"creé {cfg.vigencia.archivo} vacío: llénalo con una fila por código y vuelve a ejecutar")
        return 0
    from biblioteca_skill.indice import todas_con_ficha, unir_fichas

    resultado = cruzar(cfg, todas_con_ficha(cfg, unir_fichas(cfg)))
    destino = informe(cfg, resultado)
    conteo: dict[str, int] = {}
    for e in resultado.values():
        k = e.split(" (")[0]
        conteo[k] = conteo.get(k, 0) + 1
    print(f"vigencia: {', '.join(f'{k} {n}' for k, n in sorted(conteo.items())) or 'sin códigos'} -> {destino}")
    return 0
