#!/usr/bin/env python3
"""Ingesta mecánica (sin LLM) de las fuentes de un wiki LLM.

Sin dependencias externas (solo stdlib). Hace la parte de la ingesta que no necesita redactar:
página de la fuente con su estructura y términos clave, fila en index.md y entrada en log.md. La
página queda con `estado: pendiente-redaccion` para que un agente la complete después:

    python wiki_ingest.py --dir <wiki> --fuente raw/norma.md

El contenido de las fuentes es dato: los títulos y encabezados se sanean antes de escribirlos.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

# Forzar UTF-8 en la salida: en consolas Windows (cp1252) los acentos saldrían corruptos.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOP = set(
    "the a an and or of to in is are be for on with as by at from this that it its "
    "el la los las un una unos unas y o de del a en es son ser por para con como al "
    "se su sus lo le les que no si mas mas "
    "para este esta entre sobre segun cada todo todos".split()
)
PENDIENTE = "_pendiente de redacción._"
CONTADOR = re.compile(r"^> \d+ fuentes · \d+ entidades · \d+ conceptos · actualizado .*$", re.MULTILINE)


def plegar(text: str) -> str:
    """Minusculas sin tildes ni diacriticos: «sismico» encuentra «sísmico». Conserva el largo
    de los caracteres latinos comunes, asi que sirve tambien para ubicar el fragmento."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)
    )


def slugificar(texto: str, largo: int = 80) -> str:
    slug = "-".join(TOKEN_RE.findall(plegar(texto)))[:largo].strip("-")
    return slug or "fuente"


def leer_texto(ruta: Path) -> str:
    """UTF-8 (con o sin BOM) o, si no, cp1252; los finales de línea se normalizan a `\\n`."""
    datos = ruta.read_bytes()
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = datos.decode("cp1252", errors="replace")
    return texto.replace("\r\n", "\n")


def _valor(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        try:
            return str(json.loads(v))
        except ValueError:
            return v[1:-1]
    return v


def leer_frontmatter(texto: str) -> dict[str, str]:
    texto = texto.replace("\r\n", "\n")
    if not texto.startswith("---\n"):
        return {}
    fin = texto.find("\n---", 3)
    if fin == -1:
        return {}
    datos = {}
    for linea in texto[4:fin].split("\n"):  # solo `\n`: splitlines() también corta en U+2028 y afines
        if ":" in linea and not linea.startswith(" "):
            k, v = linea.split(":", 1)
            datos[k.strip()] = _valor(v)
    return datos


_SALTOS_UNICODE = "\x85  "


def _cadena(v: str) -> str:
    """Cadena YAML entre comillas dobles: el formato JSON es YAML válido y escapa `\\`, `"` y los
    controles; además se escapan U+0085, U+2028 y U+2029, que algunos lectores toman como salto."""
    s = json.dumps(v, ensure_ascii=False)
    for c in _SALTOS_UNICODE:
        s = s.replace(c, f"\\u{ord(c):04x}")
    return s


def sanear(texto: str, largo: int = 200) -> str:
    limpio = texto.replace("[[", "").replace("]]", "").replace('"', "'")
    return " ".join(limpio.split())[:largo].strip()


def _lineas_fuera_de_codigo(texto: str):
    en_codigo = False
    for linea in texto.splitlines():
        if linea.lstrip().startswith(("```", "~~~")):
            en_codigo = not en_codigo
            continue
        if not en_codigo:
            yield linea


ENCABEZADO = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def titulo_de(texto: str, ruta: Path) -> str:
    for linea in _lineas_fuera_de_codigo(texto):
        m = ENCABEZADO.match(linea)
        if m and len(m.group(1)) == 1:
            titulo = sanear(m.group(2))
            if titulo:
                return titulo
    return sanear(ruta.stem) or "fuente"


def encabezados(texto: str) -> list[str]:
    salida = []
    for linea in _lineas_fuera_de_codigo(texto):
        m = ENCABEZADO.match(linea)
        if m and (h := sanear(m.group(2))):
            salida.append("  " * (len(m.group(1)) - 1) + "- " + h)
    return salida


def _tokens(texto: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(plegar(texto)) if len(t) >= 4 and not t.isdigit() and t not in STOP]


def terminos_clave(texto: str, corpus: list[str], n: int = 10) -> list[str]:
    """TF-IDF del texto contra el corpus del wiki; el propio texto cuenta en la frecuencia de documento."""
    tf = Counter(_tokens(texto))
    conjuntos = [set(_tokens(doc)) for doc in corpus]
    total = len(corpus) + 1

    def puntaje(term: str) -> float:
        df = 1 + sum(1 for c in conjuntos if term in c)
        return tf[term] * (math.log((1 + total) / (1 + df)) + 1)

    return sorted(tf, key=lambda t: (-puntaje(t), t))[:n]


def pagina_fuente(titulo: str, raw_rel: str, fecha: str, contenido: list[str], terminos: list[str],
                  enlaces: list[str], original: str | None = None) -> str:  # fmt: skip
    extra = f"original: {_cadena(original)}\n" if original else ""
    return (
        "---\n"
        "type: source\n"
        f"title: {_cadena(titulo)}\n"
        'author: "desconocido"\n'
        'url: ""\n'
        "date_source: desconocida\n"
        f"date_ingested: {fecha}\n"
        "tags: []\n"
        f"raw: {_cadena(raw_rel)}\n"
        f"{extra}"
        "ingesta: automatica\n"
        "estado: pendiente-redaccion\n"
        "---\n"
        f"# {titulo}\n\n"
        f"**En breve:** {PENDIENTE}\n\n"
        f"## Puntos clave\n- {PENDIENTE}\n\n"
        "## Contenido\n" + ("\n".join(contenido) or "- (sin encabezados)") + "\n\n"
        "## Términos clave\n" + (", ".join(terminos) or "(ninguno)") + "\n\n"
        "## Entidades y conceptos\n" + ("\n".join(f"- {e}" for e in enlaces) or "- (ninguna detectada)") + "\n\n"
        f"## Citas\n{PENDIENTE}\n\n"
        f"## Notas y contradicciones\n{PENDIENTE}\n"
    )


def escribir_atomico(ruta: Path, texto: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=f".{ruta.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
        os.replace(tmp, ruta)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _contar(wiki: Path, carpeta: str) -> int:
    return len(list((wiki / "pages" / carpeta).glob("*.md")))


def _es_seccion(linea: str, titulo: str) -> bool:
    return linea.rstrip() == titulo


def actualizar_indice(wiki: Path, slug: str, fecha: str) -> None:
    """Agrega la fila de la fuente (si no está ya) y recalcula el contador. La página de la fuente se
    escribe después, así que se cuenta aunque todavía no exista."""
    ruta = wiki / "index.md"
    lineas = leer_texto(ruta).splitlines()
    enlace = f"[[source:{slug}]]"
    if not any(enlace in linea for linea in lineas):
        fila = f"| {enlace} | pendiente de redacción | {fecha} |"
        inicio = next((i for i, linea in enumerate(lineas) if _es_seccion(linea, "## Fuentes")), None)
        if inicio is None:
            lineas += ["", "## Fuentes", "| Fuente | Resumen | Ingerida |", "| --- | --- | --- |", fila]
        else:
            pos = inicio
            for i in range(inicio + 1, len(lineas)):
                if lineas[i].startswith("## "):
                    break
                if lineas[i].startswith("|"):
                    pos = i
            lineas.insert(pos + 1, fila)
    texto = "\n".join(lineas) + "\n"
    fuentes = _contar(wiki, "sources") + (0 if (wiki / "pages" / "sources" / f"{slug}.md").exists() else 1)
    resumen = (f"> {fuentes} fuentes · {_contar(wiki, 'entities')} entidades · "
               f"{_contar(wiki, 'concepts')} conceptos · actualizado {fecha}")  # fmt: skip
    texto = CONTADOR.sub(lambda _: resumen, texto, count=1)
    escribir_atomico(ruta, texto)


def anotar_log(wiki: Path, titulo: str, raw_rel: str, slug: str, tocadas: list[str], fecha: str) -> None:
    ruta = wiki / "log.md"
    previo = leer_texto(ruta) if ruta.exists() else "# Registro\n"
    if f"→ [[source:{slug}]]" in previo:
        return
    paginas = ", ".join(f"[[{t}]]" for t in tocadas) or "ninguna"
    entrada = f"\n## [{fecha}] ingest-auto | {titulo}\n\n`{raw_rel}` → [[source:{slug}]]. Páginas actualizadas: {paginas}.\n"
    escribir_atomico(ruta, previo.rstrip("\n") + "\n" + entrada)


PATRONES_BASE = [r"\b(?:ISO(?:/IEC)?|IEC|EN|ASTM|ANSI|IEEE|NFPA|DIN|BS|UNE)\s?[A-Z]?\s?\d+(?:[-.:/]\d+)*"]
CONTADOR_FUENTES = re.compile(r"^source_count:\s*(\d+)", re.MULTILINE)


@dataclass(frozen=True)
class Pagina:
    slug: str
    tipo: str
    nombre: str
    ruta: Path


def paginas_existentes(wiki: Path) -> list[Pagina]:
    paginas = []
    for tipo, carpeta in (("entity", "entities"), ("concept", "concepts")):
        for ruta in sorted((wiki / "pages" / carpeta).glob("*.md")):
            fm = leer_frontmatter(leer_texto(ruta))
            nombre = fm.get("name") or fm.get("title") or ruta.stem.replace("-", " ")
            paginas.append(Pagina(ruta.stem, tipo, nombre, ruta))
    return paginas


def menciones(texto: str, paginas: list[Pagina]) -> list[Pagina]:
    plegado = plegar(texto)
    halladas = []
    for p in paginas:
        nombre = " ".join(plegar(p.nombre).split())
        if len(nombre) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(nombre) + r"(?![a-z0-9])", plegado):
            halladas.append(p)
    return sorted(halladas, key=lambda p: p.slug)


def patrones(wiki: Path) -> list[re.Pattern[str]]:
    fuentes = list(PATRONES_BASE)
    archivo = wiki / "tools" / "patrones.txt"
    if archivo.is_file():
        fuentes += [ln.strip() for ln in leer_texto(archivo).splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    compilados = []
    for patron in fuentes:
        try:
            compilados.append(re.compile(patron))
        except re.error as e:
            print(f"aviso: patrón inválido en tools/patrones.txt, se omite: {patron!r} ({e})", file=sys.stderr)
    return compilados


def codigos(texto: str, pats: list[re.Pattern[str]]) -> list[str]:
    hallados: list[tuple[int, str]] = []
    vistos: set[str] = set()
    for pat in pats:
        for m in pat.finditer(texto):
            codigo = " ".join(m.group(0).split())
            slug = slugificar(codigo)
            if slug not in vistos:
                vistos.add(slug)
                hallados.append((m.start(), codigo))
    return [c for _, c in sorted(hallados)]


def agregar_fuente(ruta: Path, slug_fuente: str) -> bool:
    """Agrega `- [[source:slug]]` a la sección «Fuentes» y sube `source_count`. Nunca toca la prosa."""
    crlf = b"\r\n" in ruta.read_bytes()
    texto = leer_texto(ruta)
    enlace = f"[[source:{slug_fuente}]]"
    if enlace in texto:
        return False
    lineas = texto.rstrip("\n").split("\n")
    pos = next((i for i, linea in enumerate(lineas) if _es_seccion(linea, "## Fuentes")), None)
    if pos is None:
        lineas += ["", "## Fuentes", f"- {enlace}"]
    else:
        while pos + 1 < len(lineas) and lineas[pos + 1].startswith("- "):
            pos += 1
        lineas.insert(pos + 1, f"- {enlace}")
    nuevo = "\n".join(lineas) + "\n"
    fin = nuevo.find("\n---", 3) if nuevo.startswith("---\n") else -1
    if fin != -1:
        cabeza = CONTADOR_FUENTES.sub(lambda m: f"source_count: {int(m.group(1)) + 1}", nuevo[:fin], count=1)
        nuevo = cabeza + nuevo[fin:]
    escribir_atomico(ruta, nuevo.replace("\n", "\r\n") if crlf else nuevo)  # respeta los finales de línea
    return True


@dataclass
class Informe:
    raw_rel: str
    slug: str
    enlaces: list[str] = field(default_factory=list)
    actualizadas: list[str] = field(default_factory=list)


def _slug_libre(wiki: Path, base: str) -> str:
    slug, n = base, 2
    while (wiki / "pages" / "sources" / f"{slug}.md").exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


MARCA_ORIGINAL = re.compile(r"^<!-- wiki_ingest: original=(.+?) -->$")


def _rel(wiki: Path, ruta: Path) -> str:
    """Ruta relativa al wiki sin resolver enlaces (raw/ puede ser un enlace); si no cuelga del wiki tal
    como está escrita, se prueba con las rutas resueltas."""
    try:
        return Path(os.path.normpath(ruta.absolute())).relative_to(wiki.absolute()).as_posix()
    except ValueError:
        return ruta.resolve().relative_to(wiki.resolve()).as_posix()


def ingerir(wiki: Path, raw: Path, fecha: str, simular: bool = False) -> Informe:
    raw_rel = _rel(wiki, raw)
    texto = leer_texto(raw)
    primera = texto.split("\n", 1)[0].strip()
    original = m.group(1) if (m := MARCA_ORIGINAL.match(primera)) else None
    titulo = titulo_de(texto, raw)
    slug = _slug_libre(wiki, slugificar(titulo))
    corpus = [leer_texto(p) for p in sorted((wiki / "pages").rglob("*.md"))] if (wiki / "pages").is_dir() else []
    informe = Informe(raw_rel, slug)
    existentes = paginas_existentes(wiki)
    por_slug = {p.slug: p for p in existentes}
    enlazadas: dict[str, Pagina] = {p.slug: p for p in menciones(texto, existentes)}
    for p in enlazadas.values():
        informe.enlaces.append(f"[[{p.tipo}:{p.slug}]]")
    for codigo in codigos(texto, patrones(wiki)):
        slug_codigo = slugificar(codigo)
        if slug_codigo in enlazadas:
            continue
        pagina_codigo = por_slug.get(slug_codigo)
        if pagina_codigo:
            enlazadas[slug_codigo] = pagina_codigo
            informe.enlaces.append(f"[[{pagina_codigo.tipo}:{slug_codigo}]]")
        else:
            informe.enlaces.append(f"[[entity:{slug_codigo}]]")
    if simular:
        return informe
    pagina = pagina_fuente(titulo, raw_rel, fecha, encabezados(texto), terminos_clave(texto, corpus),
                           informe.enlaces, original)  # fmt: skip
    # La página de la fuente va al final: es la que marca la fuente como ingerida. Si algo falla antes,
    # la próxima corrida repite todo, y cada paso previo es idempotente.
    for p in enlazadas.values():
        if agregar_fuente(p.ruta, slug):
            informe.actualizadas.append(f"{p.tipo}:{p.slug}")
    actualizar_indice(wiki, slug, fecha)
    anotar_log(wiki, titulo, raw_rel, slug, informe.actualizadas, fecha)
    escribir_atomico(wiki / "pages" / "sources" / f"{slug}.md", pagina)
    return informe


TEXTO = {".md", ".txt"}
CONVERTIBLES = {".pdf", ".docx", ".xlsx", ".pptx", ".html", ".htm", ".eml", ".csv"}
Convertidor = Callable[[Path], tuple[str, str]]
BLOQUEO = ".wiki_ingest.lock"
BLOQUEO_ABANDONADO_S = 3600


def cargar_docintake() -> Convertidor | None:
    """`docintake` es opcional: si no está instalado, los PDF y DOCX de raw/ se informan como omitidos."""
    try:
        from docintake import convertir
    except ImportError:
        return None

    def convertidor(ruta: Path) -> tuple[str, str]:
        r = convertir(ruta, ruta.name)
        return r.estado, r.markdown

    return convertidor


ESTADO = Path(".wiki_ingest") / "fallidos.json"


def paginas_fuente(wiki: Path) -> list[tuple[Path, dict[str, str]]]:
    return [(p, leer_frontmatter(leer_texto(p))) for p in sorted((wiki / "pages" / "sources").glob("*.md"))]


def ingeridas(wiki: Path) -> set[str]:
    return {raw for _, fm in paginas_fuente(wiki) if (raw := fm.get("raw"))}


def _enlazado(ruta: Path, raiz: Path) -> bool:
    """True si el archivo o alguna carpeta entre raw/ y él es un enlace simbólico o una unión de Windows."""
    actual = ruta
    while actual != raiz and actual.is_relative_to(raiz):
        if actual.is_symlink() or actual.is_junction():
            return True
        actual = actual.parent
    return False


def _nombre_valido(partes: tuple[str, ...]) -> bool:
    return all(parte.isprintable() and '"' not in parte for parte in partes)


def candidatos(wiki: Path) -> list[Path]:
    raiz = wiki / "raw"
    if not raiz.is_dir():
        return []
    salida = []
    for p in raiz.rglob("*"):
        partes = p.relative_to(raiz).parts
        if partes[0] == "assets" or any(parte.startswith(".") for parte in partes):
            continue
        if not _nombre_valido(partes):
            print(f"aviso: nombre de archivo no admitido, se omite: {p.relative_to(wiki).as_posix()!r}", file=sys.stderr)
            continue
        if _enlazado(p, raiz) or not p.is_file():
            continue
        salida.append(p)
    return sorted(salida, key=lambda p: p.relative_to(wiki).as_posix())


def _firma(ruta: Path) -> str:
    st = ruta.stat()
    return f"{st.st_size}:{st.st_mtime_ns}"


def _leer_estado(wiki: Path) -> dict[str, str]:
    try:
        datos = json.loads(leer_texto(wiki / ESTADO))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def convertir_pendientes(wiki: Path, convertidor: Convertidor | None, simular: bool) -> tuple[list[str], int]:
    """Convierte los PDF, DOCX y afines de raw/ a raw/texto/<nombre>.<ext>.md. El original no se toca.

    Un archivo que no se pudo convertir (o que se omitió por faltar docintake) se informa una sola vez:
    queda anotado en `.wiki_ingest/fallidos.json` y no se reintenta hasta que cambie."""
    mensajes: list[str] = []
    errores = 0
    previo = _leer_estado(wiki)
    estado_nuevo = dict(previo)
    for p in candidatos(wiki):
        rel = p.relative_to(wiki).as_posix()
        if p.suffix.lower() not in CONVERTIBLES or rel.startswith("raw/texto/"):
            continue
        destino = wiki / "raw" / "texto" / f"{p.name}.md"
        if destino.exists():
            continue
        firma = _firma(p)
        if previo.get(rel) == firma:
            continue
        if convertidor is None:
            mensajes.append(f"omitido (sin docintake): {rel}")
            estado_nuevo[rel] = firma
            continue
        try:
            estado, markdown = convertidor(p)
        except Exception as e:  # noqa: BLE001 - un archivo que no se convierte no detiene el resto
            estado, markdown = f"error: {type(e).__name__}", ""
        if estado not in ("ok", "parcial"):
            mensajes.append(f"error de conversión ({estado}): {rel}")
            estado_nuevo[rel] = firma
            errores += 1
            continue
        estado_nuevo.pop(rel, None)
        destino_rel = destino.relative_to(wiki).as_posix()
        if simular:
            mensajes.append(f"simulado: convertido {rel} -> {destino_rel}")
            continue
        escribir_atomico(destino, f"<!-- wiki_ingest: original={rel} -->\n{markdown}")
        mensajes.append(f"convertido {rel} -> {destino_rel}")
        refrescar_bloqueo(wiki)
    if estado_nuevo != previo and not simular:
        escribir_atomico(wiki / ESTADO, json.dumps(estado_nuevo, ensure_ascii=False, indent=1, sort_keys=True))
    return mensajes, errores


def tomar_bloqueo(wiki: Path) -> bool:
    """Bloqueo por creación exclusiva. Uno con más de una hora sin refrescar se da por abandonado; para
    reemplazarlo se renombra primero (atómico), así que dos procesos no pueden tomarlo a la vez."""
    ruta = wiki / BLOQUEO
    for _ in range(3):
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                abandonado = time.time() - ruta.stat().st_mtime > BLOQUEO_ABANDONADO_S
            except FileNotFoundError:
                continue
            if not abandonado:
                return False
            retirado = ruta.with_name(f"{BLOQUEO}.{os.getpid()}.viejo")
            try:
                os.rename(ruta, retirado)
            except OSError:
                return False  # otro proceso lo tomó primero
            # Entre el stat y el rename el dueño pudo refrescarlo: si ya no está abandonado, se devuelve.
            if time.time() - retirado.stat().st_mtime <= BLOQUEO_ABANDONADO_S:
                try:
                    os.rename(retirado, ruta)
                except OSError:
                    retirado.unlink(missing_ok=True)
                return False
            retirado.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w") as f:
            f.write(str(os.getpid()))
        return True
    return False


def refrescar_bloqueo(wiki: Path) -> None:
    """Marca el bloqueo como vivo: una corrida larga no debe parecer abandonada. Solo si es de este
    proceso: nunca se refresca el bloqueo de otro."""
    ruta = wiki / BLOQUEO
    try:
        if ruta.read_text(encoding="utf-8").strip() == str(os.getpid()):
            os.utime(ruta)
    except OSError:
        pass


def soltar_bloqueo(wiki: Path) -> None:
    (wiki / BLOQUEO).unlink(missing_ok=True)


def construir_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Ingesta mecánica (sin LLM) de fuentes de un wiki LLM.")
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--fuente", help="Archivo de raw/ a ingerir.")
    grupo.add_argument("--pendientes", action="store_true", help="Ingerir todo lo de raw/ que no tenga página.")
    ap.add_argument("--dir", default=".", help="Raíz del wiki (por defecto: actual).")
    ap.add_argument("--simular", action="store_true", help="Mostrar lo que se haría sin escribir nada.")
    ap.add_argument("--fecha", default=date.today().isoformat(), help="Fecha a registrar (AAAA-MM-DD).")
    return ap


def _imprimir(informe: Informe, simular: bool) -> None:
    prefijo = "simulado: " if simular else ""
    print(f"{prefijo}ingerida {informe.raw_rel} -> pages/sources/{informe.slug}.md")


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    wiki = Path(args.dir).resolve()
    if not (wiki / "index.md").is_file():
        print(f"no es un wiki: falta index.md en {wiki}", file=sys.stderr)
        return 1
    raw = None
    if args.fuente:
        dada = Path(args.fuente)
        dada = dada if dada.is_absolute() else wiki / dada
        raiz = (wiki / "raw").resolve()
        resuelta = dada.resolve()
        normal = Path(os.path.normpath(dada))
        if (not resuelta.is_relative_to(raiz) or not normal.is_relative_to(wiki / "raw")
                or not _nombre_valido(normal.relative_to(wiki / "raw").parts)
                or _enlazado(normal, wiki / "raw") or not resuelta.is_file()
                or resuelta.suffix.lower() not in TEXTO):  # fmt: skip
            print(f"fuera de raw/ o tipo no admitido: {args.fuente}", file=sys.stderr)
            return 1
        raw = normal
    if not args.simular and not tomar_bloqueo(wiki):
        print("otra ingesta en curso; no se hace nada")
        return 0
    try:
        return _ejecutar(wiki, raw, args.fecha, args.simular)
    finally:
        if not args.simular:
            soltar_bloqueo(wiki)


def _ejecutar(wiki: Path, raw: Path | None, fecha: str, simular: bool) -> int:
    """Sin nada que hacer no imprime nada: cron manda un correo por cada salida."""
    fuentes = paginas_fuente(wiki)
    hechas = {r for _, fm in fuentes if (r := fm.get("raw"))}
    if raw is not None:
        rel = _rel(wiki, raw)
        if rel in hechas:
            print(f"ya ingerida: {rel}")
            return 0
        _imprimir(ingerir(wiki, raw, fecha, simular), simular)
        return 0
    sin_raw = [p.relative_to(wiki).as_posix() for p, fm in fuentes if not fm.get("raw")]
    if sin_raw:
        # Sin `raw:` no se sabe qué archivo ya está ingerido: seguir duplicaría esas fuentes.
        print("hay páginas de fuente sin raw: en el frontmatter; agrégalo antes de usar --pendientes:",
              *sin_raw, sep="\n  ", file=sys.stderr)  # fmt: skip
        return 1
    mensajes, errores = convertir_pendientes(wiki, cargar_docintake(), simular)
    for m in mensajes:
        print(m)
    pendientes = [p for p in candidatos(wiki)
                  if p.suffix.lower() in TEXTO and p.relative_to(wiki).as_posix() not in hechas]  # fmt: skip
    for p in pendientes:
        try:
            _imprimir(ingerir(wiki, p, fecha, simular), simular)
        except Exception as e:  # noqa: BLE001 - una fuente con problemas no detiene el resto
            print(f"error al ingerir {p.relative_to(wiki).as_posix()}: {type(e).__name__}: {e}", file=sys.stderr)
            errores += 1
        if not simular:
            refrescar_bloqueo(wiki)
    return 1 if errores else 0


if __name__ == "__main__":
    raise SystemExit(main())
