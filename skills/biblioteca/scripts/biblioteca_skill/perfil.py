"""Perfil de convenciones: tipos, disciplinas, códigos reconocibles y plantillas de nombre.

Un perfil es un archivo TOML con reglas (nunca con datos de documentos). Sin perfil se usa
`PERFIL_GENERICO`: `<código u organismo> <año> - <título>`.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from biblioteca_skill.comun import limpiar_nombre


class PerfilError(ValueError):
    pass


@dataclass(frozen=True)
class ReglaCodigo:
    tipo: str
    patron: re.Pattern
    plantilla: str


@dataclass(frozen=True)
class Codigo:
    tipo: str
    numero: str
    parte: str
    anio: str


@dataclass(frozen=True)
class Perfil:
    nombre: str
    contexto: str
    tipos: tuple[str, ...]
    disciplinas: tuple[str, ...]
    codigos: tuple[ReglaCodigo, ...] = ()
    nombres: dict[str, str] = field(default_factory=dict)
    vigencia_patron: re.Pattern | None = None


TIPOS_GENERICOS = (
    "norma", "ley", "decreto", "reglamento", "manual", "guia", "libro", "articulo", "tesis", "catalogo",
    "ficha_tecnica", "plantilla", "informe", "presentacion", "otro",
)  # fmt: skip

PERFIL_GENERICO = Perfil(nombre="generico", contexto="", tipos=TIPOS_GENERICOS, disciplinas=())

_PLANTILLA_GENERICA = "{codigo_u_organismo}[ {anio}] - {titulo}"
_CAMPO = re.compile(r"\{(\w+)\}")
_OPCIONAL = re.compile(r"\[([^\[\]]*)\]")


def _regex(texto: str, donde: str) -> re.Pattern:
    try:
        return re.compile(texto)
    except re.error as e:
        raise PerfilError(f"{donde}: expresión regular inválida ({e})") from e


def cargar_perfil(ruta: Path | None) -> Perfil:
    if ruta is None:
        return PERFIL_GENERICO
    try:
        datos = tomllib.loads(Path(ruta).read_text(encoding="utf-8"))
    except OSError as e:
        raise PerfilError(f"no se pudo leer el perfil {ruta}: {e.strerror or e}") from e
    except tomllib.TOMLDecodeError as e:
        raise PerfilError(f"perfil {ruta}: TOML inválido: {e}") from e
    codigos = []
    for i, c in enumerate(datos.get("codigos", []), 1):
        if not all(isinstance(c.get(k), str) and c.get(k) for k in ("tipo", "patron", "plantilla")):
            raise PerfilError(f"perfil {ruta}: [[codigos]] n.º {i} necesita tipo, patron y plantilla")
        codigos.append(ReglaCodigo(c["tipo"], _regex(c["patron"], f"codigos n.º {i}"), c["plantilla"]))
    vig = datos.get("vigencia", {}).get("patron", "")
    return Perfil(
        nombre=str(datos.get("nombre", Path(ruta).stem)),
        contexto=str(datos.get("contexto", "")),
        tipos=tuple(str(x) for x in datos.get("tipos", TIPOS_GENERICOS)),
        disciplinas=tuple(str(x) for x in datos.get("disciplinas", ())),
        codigos=tuple(codigos),
        nombres={str(k): str(v) for k, v in datos.get("nombres", {}).items()},
        vigencia_patron=_regex(vig, "vigencia") if vig else None,
    )


def expandir_anio(anio: str | None) -> str:
    if not anio:
        return ""
    if len(anio) == 2:
        return ("19" if int(anio) > 30 else "20") + anio
    return anio


def _codigo_de(regla_tipo: str, m: re.Match) -> Codigo:
    g = m.groupdict()
    return Codigo(regla_tipo, (g.get("numero") or "").strip(), g.get("parte") or "", expandir_anio(g.get("anio")))


def reconocer_codigo(perfil: Perfil, texto: str) -> Codigo | None:
    """Primer código del perfil que aparece en `texto`, o None."""
    for regla in perfil.codigos:
        m = regla.patron.search(texto or "")
        if m and (m.groupdict().get("numero") or "").strip():
            return _codigo_de(regla.tipo, m)
    return None


def _rellenar(plantilla: str, valores: dict[str, str]) -> str | None:
    """Rellena `{campo}`; un tramo `[...]` se omite si le falta un campo. Sin un campo obligatorio, None."""

    def opcional(m: re.Match) -> str:
        campos = _CAMPO.findall(m.group(1))
        if any(not valores.get(c) for c in campos):
            return ""
        return _CAMPO.sub(lambda x: valores[x.group(1)], m.group(1))

    texto = _OPCIONAL.sub(opcional, plantilla)
    if any(not valores.get(c) for c in _CAMPO.findall(texto)):
        return None
    return _CAMPO.sub(lambda x: valores[x.group(1)], texto)


def nombre_propuesto(perfil: Perfil, ficha: dict, max_nombre: int) -> str:
    """Nombre de archivo (sin extensión) según el perfil, limpio y dentro del tope."""
    valores = {k: str(v).strip() for k, v in ficha.items() if isinstance(v, str | int) and str(v).strip()}
    texto_codigo = valores.get("codigo", "")
    for regla in perfil.codigos:
        m = regla.patron.search(texto_codigo)
        if m and (m.groupdict().get("numero") or "").strip():
            c = _codigo_de(regla.tipo, m)
            v = dict(valores, numero=c.numero, parte=c.parte, anio=c.anio or valores.get("anio", ""),
                     edicion=c.anio, codigo=m.group(0).strip())  # fmt: skip
            nombre = _rellenar(regla.plantilla, v)
            if nombre:
                return limpiar_nombre(nombre, max_nombre)
    tipo = valores.get("tipo", "")
    if tipo in perfil.nombres:
        nombre = _rellenar(perfil.nombres[tipo], valores)
        if nombre:
            return limpiar_nombre(nombre, max_nombre)
    v = dict(valores, codigo_u_organismo=valores.get("codigo") or valores.get("organismo", ""))
    if not v.get("titulo") and v.get("nombre_sugerido"):
        return limpiar_nombre(v["nombre_sugerido"], max_nombre)
    nombre = _rellenar(_PLANTILLA_GENERICA, v) or v.get("titulo", "")
    return limpiar_nombre(nombre, max_nombre)
