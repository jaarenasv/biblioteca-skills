#!/usr/bin/env python3
"""Buscador BM25 sobre las paginas markdown de un wiki LLM.

Sin dependencias externas (solo stdlib). Indexa todos los .md de un directorio
de wiki, los rankea contra una consulta con BM25 y devuelve los mejores aciertos
con un fragmento de contexto. Pensado para que el agente haga shell-out:

    python wiki_search.py "consulta de varias palabras" --dir . --top 8

Convenciones:
- Excluye raw/ (fuentes inmutables) por defecto; usa --include-raw para indexarlas.
- Excluye archivos dentro de carpetas que empiecen por '.'.
- Trata index.md y log.md como paginas mas (suelen ser utiles como primer salto).
"""
from __future__ import annotations

import argparse
import math
import re
import sys
import unicodedata
from pathlib import Path

# Forzar UTF-8 en la salida: en consolas Windows (cp1252) los acentos de los
# snippets saldrian corruptos. No afecta a los archivos, solo a lo impreso.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

TOKEN_RE = re.compile(r"[a-z0-9]+")
# Stopwords minimas ES/EN para reducir ruido sin instalar nada.
STOP = set(
    "the a an and or of to in is are be for on with as by at from this that it its "
    "el la los las un una unos unas y o de del a en es son ser por para con como al "
    "se su sus lo le les que no si mas mas".split()
)


def plegar(text: str) -> str:
    """Minusculas sin tildes ni diacriticos: «sismico» encuentra «sísmico». Conserva el largo
    de los caracteres latinos comunes, asi que sirve tambien para ubicar el fragmento."""
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c)
    )


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(plegar(text)) if t not in STOP]


def gather_docs(root: Path, include_raw: bool) -> list[Path]:
    docs: list[Path] = []
    for p in root.rglob("*.md"):
        parts = {part.lower() for part in p.relative_to(root).parts}
        if any(part.startswith(".") for part in p.relative_to(root).parts):
            continue
        if not include_raw and "raw" in parts:
            continue
        docs.append(p)
    return docs


def make_snippet(text: str, query_terms: set[str], width: int = 240) -> str:
    lowered = plegar(text)
    pos = -1
    for term in query_terms:
        i = lowered.find(term)
        if i != -1 and (pos == -1 or i < pos):
            pos = i
    if pos == -1:
        snippet = text[:width]
    else:
        start = max(0, pos - width // 3)
        snippet = text[start : start + width]
    return " ".join(snippet.split())


def bm25_search(root: Path, query: str, top: int, include_raw: bool) -> int:
    docs = gather_docs(root, include_raw)
    if not docs:
        print(f"No se encontraron archivos .md bajo {root}", file=sys.stderr)
        return 1

    raw_texts: dict[Path, str] = {}
    tokenized: dict[Path, list[str]] = {}
    for d in docs:
        try:
            txt = d.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        raw_texts[d] = txt
        tokenized[d] = tokenize(txt)

    n = len(tokenized)
    avgdl = sum(len(t) for t in tokenized.values()) / max(1, n)
    # document frequency
    df: dict[str, int] = {}
    for toks in tokenized.values():
        for term in set(toks):
            df[term] = df.get(term, 0) + 1

    q_terms = tokenize(query)
    if not q_terms:
        print("Consulta vacia tras quitar stopwords.", file=sys.stderr)
        return 1

    k1, b = 1.5, 0.75
    scores: list[tuple[float, Path]] = []
    for d, toks in tokenized.items():
        if not toks:
            continue
        dl = len(toks)
        freq: dict[str, int] = {}
        for t in toks:
            freq[t] = freq.get(t, 0) + 1
        score = 0.0
        for term in q_terms:
            if term not in freq:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            tf = freq[term]
            denom = tf + k1 * (1 - b + b * dl / avgdl)
            score += idf * (tf * (k1 + 1)) / denom
        if score > 0:
            scores.append((score, d))

    scores.sort(key=lambda x: x[0], reverse=True)
    if not scores:
        print("Sin coincidencias.", file=sys.stderr)
        return 0

    q_set = set(q_terms)
    for rank, (score, d) in enumerate(scores[:top], 1):
        rel = d.relative_to(root).as_posix()
        snippet = make_snippet(raw_texts.get(d, ""), q_set)
        print(f"{rank:2}. [{score:6.2f}] {rel}")
        print(f"      {snippet}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Busqueda BM25 sobre un wiki markdown.")
    ap.add_argument("query", help="Consulta (varias palabras permitidas).")
    ap.add_argument("--dir", default=".", help="Raiz del wiki (por defecto: actual).")
    ap.add_argument("--top", type=int, default=8, help="Numero de resultados.")
    ap.add_argument("--include-raw", action="store_true", help="Indexar tambien raw/.")
    args = ap.parse_args()
    root = Path(args.dir).resolve()
    if not root.is_dir():
        print(f"No es un directorio: {root}", file=sys.stderr)
        return 1
    return bm25_search(root, args.query, args.top, args.include_raw)


if __name__ == "__main__":
    raise SystemExit(main())
