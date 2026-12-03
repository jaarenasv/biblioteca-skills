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
import math
import os
import re
import sys
import tempfile
import unicodedata
from collections import Counter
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
    datos = ruta.read_bytes()
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return datos.decode("cp1252", errors="replace")


def leer_frontmatter(texto: str) -> dict[str, str]:
    if not texto.startswith("---\n"):
        return {}
    fin = texto.find("\n---", 3)
    if fin == -1:
        return {}
    datos = {}
    for linea in texto[4:fin].splitlines():
        if ":" in linea and not linea.startswith(" "):
            k, v = linea.split(":", 1)
            datos[k.strip()] = v.strip().strip('"')
    return datos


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
    extra = f'original: "{original}"\n' if original else ""
    return (
        "---\n"
        "type: source\n"
        f'title: "{titulo}"\n'
        'author: "desconocido"\n'
        'url: ""\n'
        "date_source: desconocida\n"
        f"date_ingested: {fecha}\n"
        "tags: []\n"
        f'raw: "{raw_rel}"\n'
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


def actualizar_indice(wiki: Path, slug: str, fecha: str) -> None:
    ruta = wiki / "index.md"
    lineas = ruta.read_text(encoding="utf-8").splitlines()
    fila = f"| [[source:{slug}]] | pendiente de redacción | {fecha} |"
    try:
        inicio = lineas.index("## Fuentes")
    except ValueError:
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
    resumen = (f"> {_contar(wiki, 'sources')} fuentes · {_contar(wiki, 'entities')} entidades · "
               f"{_contar(wiki, 'concepts')} conceptos · actualizado {fecha}")  # fmt: skip
    texto = CONTADOR.sub(lambda _: resumen, texto, count=1)
    escribir_atomico(ruta, texto)


def anotar_log(wiki: Path, titulo: str, raw_rel: str, slug: str, tocadas: list[str], fecha: str) -> None:
    ruta = wiki / "log.md"
    previo = ruta.read_text(encoding="utf-8") if ruta.exists() else "# Registro\n"
    paginas = ", ".join(f"[[{t}]]" for t in tocadas) or "ninguna"
    entrada = f"\n## [{fecha}] ingest-auto | {titulo}\n\n`{raw_rel}` → [[source:{slug}]]. Páginas actualizadas: {paginas}.\n"
    escribir_atomico(ruta, previo.rstrip("\n") + "\n" + entrada)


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


def ingerir(wiki: Path, raw: Path, fecha: str, simular: bool = False) -> Informe:
    raw_rel = raw.resolve().relative_to(wiki.resolve()).as_posix()
    texto = leer_texto(raw)
    titulo = titulo_de(texto, raw)
    slug = _slug_libre(wiki, slugificar(titulo))
    corpus = [leer_texto(p) for p in sorted((wiki / "pages").rglob("*.md"))] if (wiki / "pages").is_dir() else []
    informe = Informe(raw_rel, slug)
    if simular:
        return informe
    pagina = pagina_fuente(titulo, raw_rel, fecha, encabezados(texto), terminos_clave(texto, corpus), informe.enlaces)
    escribir_atomico(wiki / "pages" / "sources" / f"{slug}.md", pagina)
    actualizar_indice(wiki, slug, fecha)
    anotar_log(wiki, titulo, raw_rel, slug, informe.actualizadas, fecha)
    return informe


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
    if args.fuente:
        raw = Path(args.fuente)
        raw = raw if raw.is_absolute() else wiki / raw
        _imprimir(ingerir(wiki, raw, args.fecha, args.simular), args.simular)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
