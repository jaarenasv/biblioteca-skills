"""Configuración de la biblioteca: `biblioteca.toml` en su raíz.

Toda ruta relativa se resuelve contra la carpeta del toml. Un error sale como `ConfigError`, con un
mensaje en español que dice qué corregir; nada se crea ni se mueve antes de tener una configuración válida.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from biblioteca_skill.perfil import Perfil, PerfilError, cargar_perfil

NOMBRE = "biblioteca.toml"
SKILL = Path(__file__).resolve().parent.parent.parent
PLANTILLA = SKILL / "plantillas" / NOMBRE

# Topes de docintake: la configuración solo puede bajarlos.
MAX_PDF_PAGINAS = 500
MAX_ARCHIVO_MB = 50

_CLAVES_SECRETAS = ("clave", "api_key", "apikey", "key", "token", "secreto")
_HOSTS_LOCALES = ("localhost", "127.0.0.1", "::1")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class OpcionesClasificador:
    url: str
    modelo: str
    clave_env: str
    hilos: int
    max_caracteres: int
    segundos: int
    extra: dict = field(default_factory=dict)

    @property
    def es_local(self) -> bool:
        return (urlparse(self.url).hostname or "") in _HOSTS_LOCALES


@dataclass(frozen=True)
class OpcionesOcr:
    idiomas: str = "spa+eng"
    lote_paginas: int = 25


@dataclass(frozen=True)
class OpcionesConversion:
    procesos: int = 3
    pdf_paginas: int = MAX_PDF_PAGINAS
    archivo_mb: int = MAX_ARCHIVO_MB
    partes_paginas: int = 150
    partes_mb: int = 40


@dataclass(frozen=True)
class OpcionesVigencia:
    archivo: Path


@dataclass(frozen=True)
class OpcionesReclasificacion:
    no_renombrar: tuple[str, ...] = ()
    buscar_citas_en: tuple[Path, ...] = ()


@dataclass(frozen=True)
class Config:
    raiz: Path
    nombre: str
    originales: Path
    texto: Path
    registros: Path
    indice: Path
    wiki: Path | None
    carpetas: tuple[str, ...]
    revisar: str
    descripciones: dict[str, str]
    subcarpeta_por: dict[str, str]
    extensiones: frozenset[str]
    max_nombre: int
    separador_csv: str
    clasificador: OpcionesClasificador | None
    ocr: OpcionesOcr
    conversion: OpcionesConversion
    perfil: Perfil
    vigencia: OpcionesVigencia | None
    reclasificacion: OpcionesReclasificacion


def buscar(desde: Path | None = None) -> Path:
    actual = Path(desde or Path.cwd()).resolve()
    for carpeta in (actual, *actual.parents):
        candidato = carpeta / NOMBRE
        if candidato.is_file():
            return candidato
    raise ConfigError(
        f"no se encontró {NOMBRE} en {actual} ni en sus carpetas superiores. "
        f"Indica la biblioteca con --config o créala con: biblioteca.py iniciar <carpeta>"
    )


def _tabla(datos: dict, nombre: str) -> dict:
    t = datos.get(nombre, {})
    if not isinstance(t, dict):
        raise ConfigError(f"[{nombre}] debe ser una tabla")
    return t


def _texto(t: dict, clave: str, defecto: str, donde: str) -> str:
    v = t.get(clave, defecto)
    if not isinstance(v, str):
        raise ConfigError(f"[{donde}] {clave} debe ser texto")
    return v


def _entero(t: dict, clave: str, defecto: int, donde: str, *, maximo: int | None = None) -> int:
    v = t.get(clave, defecto)
    if isinstance(v, bool) or not isinstance(v, int) or v <= 0:
        raise ConfigError(f"[{donde}] {clave} debe ser un entero mayor que 0")
    if maximo is not None and v > maximo:
        raise ConfigError(f"[{donde}] {clave} = {v} supera el tope de docintake ({maximo})")
    return v


def _lista(t: dict, clave: str, donde: str) -> tuple[str, ...]:
    v = t.get(clave, [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ConfigError(f"[{donde}] {clave} debe ser una lista de textos")
    return tuple(v)


def _ruta(base: Path, valor: str) -> Path:
    return (base / Path(valor).expanduser()).resolve()


def _dentro(a: Path, b: Path) -> bool:
    return a == b or b in a.parents


def _nombre_carpeta(c: str) -> bool:
    return bool(c) and c not in (".", "..") and not re.search(r'[\\/:*?"<>|\x00-\x1f]', c)


def cargar(ruta: Path | None = None, *, desde: Path | None = None) -> Config:
    ruta = Path(ruta).resolve() if ruta else buscar(desde)
    if ruta.is_dir():
        ruta = ruta / NOMBRE
    try:
        datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ConfigError(f"no existe {ruta} (se esperaba un {NOMBRE})") from e
    except OSError as e:
        raise ConfigError(f"no se pudo leer {ruta}: {e.strerror or e}") from e
    except tomllib.TOMLDecodeError as e:
        m = re.search(r"line (\d+)", str(e))
        linea = f" en la línea {m.group(1)}" if m else ""
        raise ConfigError(f"{ruta}: el TOML no es válido{linea} ({e})") from e
    base = ruta.parent
    if datos.get("version", 1) != 1:
        raise ConfigError(f"{ruta}: version {datos.get('version')!r} no soportada (se espera 1)")

    rutas = _tabla(datos, "rutas")
    originales = _ruta(base, _texto(rutas, "originales", "originales", "rutas"))
    texto = _ruta(base, _texto(rutas, "texto", "texto", "rutas"))
    registros = _ruta(base, _texto(rutas, "registros", "registros", "rutas"))
    indice = _ruta(base, _texto(rutas, "indice", "originales", "rutas"))
    wiki_txt = _texto(rutas, "wiki", "", "rutas")
    wiki = _ruta(base, wiki_txt) if wiki_txt else None
    nombres = {"originales": originales, "texto": texto, "registros": registros}
    for na, a in nombres.items():
        for nb, b in nombres.items():
            if na != nb and _dentro(a, b):
                raise ConfigError(f"[rutas] {na} ({a}) no puede estar dentro de {nb} ({b}) ni ser la misma carpeta")
    for nb in ("texto", "registros"):
        if _dentro(indice, nombres[nb]):
            raise ConfigError(f"[rutas] indice no puede estar dentro de {nb}")

    tax = _tabla(datos, "taxonomia")
    carpetas = _lista(tax, "carpetas", "taxonomia")
    if not carpetas:
        raise ConfigError("[taxonomia] carpetas no puede estar vacía")
    malas = [c for c in carpetas if not _nombre_carpeta(c)]
    if malas:
        raise ConfigError(f"[taxonomia] nombres de carpeta inválidos: {malas}")
    revisar = _texto(tax, "revisar", "99_REVISAR", "taxonomia")
    if revisar not in carpetas:
        raise ConfigError(f"[taxonomia] revisar = {revisar!r} debe estar en carpetas")
    descripciones = {str(k): str(v) for k, v in _tabla(tax, "descripciones").items()}
    subcarpeta_por = {str(k): str(v) for k, v in _tabla(tax, "subcarpeta_por").items()}
    for c, campo in subcarpeta_por.items():
        if campo not in ("disciplina", "organismo", "tipo"):
            raise ConfigError(f"[taxonomia.subcarpeta_por] {c} = {campo!r}: usa disciplina, organismo o tipo")

    docs = _tabla(datos, "documentos")
    extensiones = frozenset(e.lower() if e.startswith(".") else "." + e.lower() for e in _lista(docs, "extensiones", "documentos"))
    max_nombre = _entero(docs, "max_nombre", 120, "documentos", maximo=240)

    separador = _texto(_tabla(datos, "formato"), "separador_csv", ";", "formato")
    if len(separador) != 1:
        raise ConfigError("[formato] separador_csv debe ser un solo carácter")

    clasificador = _clasificador(_tabla(datos, "clasificador"))

    conv = _tabla(datos, "conversion")
    conversion = OpcionesConversion(
        procesos=_entero(conv, "procesos", 3, "conversion"),
        pdf_paginas=_entero(conv, "pdf_paginas", MAX_PDF_PAGINAS, "conversion", maximo=MAX_PDF_PAGINAS),
        archivo_mb=_entero(conv, "archivo_mb", MAX_ARCHIVO_MB, "conversion", maximo=MAX_ARCHIVO_MB),
        partes_paginas=_entero(conv, "partes_paginas", 150, "conversion", maximo=MAX_PDF_PAGINAS),
        partes_mb=_entero(conv, "partes_mb", 40, "conversion", maximo=MAX_ARCHIVO_MB),
    )
    if conversion.partes_mb > conversion.archivo_mb:
        raise ConfigError("[conversion] partes_mb no puede superar archivo_mb")
    if conversion.partes_paginas > conversion.pdf_paginas:
        raise ConfigError("[conversion] partes_paginas no puede superar pdf_paginas")

    o = _tabla(datos, "ocr")
    idiomas = _texto(o, "idiomas", "spa+eng", "ocr")
    if not re.fullmatch(r"[A-Za-z_]+(\+[A-Za-z_]+)*", idiomas):
        raise ConfigError("[ocr] idiomas debe tener la forma spa+eng")
    ocr = OpcionesOcr(idiomas=idiomas, lote_paginas=_entero(o, "lote_paginas", 25, "ocr"))

    archivo_perfil = _texto(_tabla(datos, "perfil"), "archivo", "", "perfil")
    perfil = _perfil(base, archivo_perfil)

    v = _tabla(datos, "vigencia")
    vigencia = None
    if v.get("activa", False) is True:
        vigencia = OpcionesVigencia(archivo=_ruta(base, _texto(v, "archivo", "registros/vigencia.csv", "vigencia")))

    rc = _tabla(datos, "reclasificacion")
    reclasificacion = OpcionesReclasificacion(
        no_renombrar=_lista(rc, "no_renombrar", "reclasificacion"),
        buscar_citas_en=tuple(_ruta(base, x) for x in _lista(rc, "buscar_citas_en", "reclasificacion")),
    )

    return Config(
        raiz=base, nombre=_texto(datos, "nombre", "Biblioteca", "raíz"), originales=originales, texto=texto,
        registros=registros, indice=indice, wiki=wiki, carpetas=carpetas, revisar=revisar,
        descripciones=descripciones, subcarpeta_por=subcarpeta_por, extensiones=extensiones,
        max_nombre=max_nombre, separador_csv=separador, clasificador=clasificador, ocr=ocr,
        conversion=conversion, perfil=perfil, vigencia=vigencia, reclasificacion=reclasificacion,
    )  # fmt: skip


def _clasificador(t: dict) -> OpcionesClasificador | None:
    for clave in t:
        if clave.lower() in _CLAVES_SECRETAS:
            raise ConfigError(
                f"[clasificador] {clave}: la clave nunca va en el archivo; usa clave_env con el NOMBRE de una "
                "variable de entorno"
            )
    url = _texto(t, "url", "", "clasificador").strip()
    if not url:
        return None
    if urlparse(url).scheme not in ("http", "https") or not urlparse(url).hostname:
        raise ConfigError("[clasificador] url debe empezar con http:// o https://")
    clave_env = _texto(t, "clave_env", "", "clasificador")
    if clave_env and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", clave_env):
        raise ConfigError("[clasificador] clave_env debe ser el nombre de una variable de entorno, no la clave")
    extra = t.get("extra", {})
    if not isinstance(extra, dict):
        raise ConfigError("[clasificador] extra debe ser una tabla")
    return OpcionesClasificador(
        url=url.rstrip("/"),
        modelo=_texto(t, "modelo", "", "clasificador"),
        clave_env=clave_env,
        hilos=_entero(t, "hilos", 2, "clasificador"),
        max_caracteres=_entero(t, "max_caracteres", 3500, "clasificador"),
        segundos=_entero(t, "segundos", 600, "clasificador"),
        extra=dict(extra),
    )


def _perfil(base: Path, archivo: str) -> Perfil:
    if not archivo:
        return cargar_perfil(None)
    candidatos = [_ruta(base, archivo), (SKILL / archivo).resolve()]
    ruta = next((c for c in candidatos if c.is_file()), None)
    if ruta is None:
        raise ConfigError(f"[perfil] no existe {archivo} (se buscó junto a {NOMBRE} y en la skill)")
    try:
        return cargar_perfil(ruta)
    except PerfilError as e:
        raise ConfigError(str(e)) from e


def iniciar(carpeta: Path) -> Path:
    """Crea `biblioteca.toml` desde la plantilla y las carpetas base. No toca una biblioteca existente."""
    carpeta = Path(carpeta).resolve()
    destino = carpeta / NOMBRE
    if destino.exists():
        raise ConfigError(f"ya existe {destino}; no se sobrescribe")
    carpeta.mkdir(parents=True, exist_ok=True)
    with open(destino, "x", encoding="utf-8", newline="\n") as f:
        f.write(PLANTILLA.read_text(encoding="utf-8"))
    cfg = cargar(destino)
    for c in cfg.carpetas:
        (cfg.originales / c).mkdir(parents=True, exist_ok=True)
    cfg.texto.mkdir(parents=True, exist_ok=True)
    cfg.registros.mkdir(parents=True, exist_ok=True)
    return destino
