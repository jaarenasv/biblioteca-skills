"""Buscador de texto completo (SQLite FTS5, BM25 por trozos): `indexar` y `buscar`.

Indexa el espejo Markdown por página (marcas `<!-- docintake: pagina=N -->`) o por bloques, sin tildes
ni mayúsculas. El índice se arma en un archivo temporal y reemplaza al anterior solo al final.
"""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass

from biblioteca_skill import cli
from biblioteca_skill.config import Config
from biblioteca_skill.conversion import MARCA_PARTES

PAGINA = re.compile(r"<!-- docintake: pagina=(\d+) -->")
LOTE = re.compile(r"<!-- páginas (\d+)–\d+ -->")  # OCR por lotes: docintake numera desde 1 en cada lote
COMENTARIO = re.compile(r"<!--.*?-->", re.DOTALL)
BLOQUE, SOLAPE = 3000, 200


@dataclass(frozen=True)
class Acierto:
    ruta: str
    pagina: int
    extracto: str


def _db(cfg: Config):
    return cfg.texto / "buscador.sqlite"


def trozos(texto: str) -> Iterator[tuple[int, str]]:
    """(página, texto) por marca de página; sin marcas, bloques con solape y página 0."""
    partes = PAGINA.split(texto)
    if len(partes) == 1:
        for k in range(0, len(texto), BLOQUE):
            yield 0, texto[k : k + BLOQUE + SOLAPE]
        return
    lotes = not texto.startswith(MARCA_PARTES)

    def desfase_de(segmento: str, actual: int) -> int:
        m = LOTE.findall(segmento) if lotes else []
        return int(m[-1]) - 1 if m else actual

    desfase = desfase_de(partes[0], 0)
    if partes[0].strip():
        yield 0, partes[0]
    for i in range(1, len(partes), 2):
        yield int(partes[i]) + desfase, partes[i + 1]
        desfase = desfase_de(partes[i + 1], desfase)


def indexar(cfg: Config) -> tuple[int, int]:
    """Reindexa todo el espejo. Devuelve (documentos, trozos)."""
    destino = _db(cfg)
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(tmp)
    docs = n = 0
    try:
        c.execute("CREATE VIRTUAL TABLE t USING fts5(ruta UNINDEXED, carpeta UNINDEXED, pagina UNINDEXED, titulo, "
                  "texto, tokenize='unicode61 remove_diacritics 2')")  # fmt: skip
        for p in sorted(cfg.texto.rglob("*.md")):
            rel = p.relative_to(cfg.texto).as_posix()
            if "/" not in rel:  # notas y registros de la raíz del espejo
                continue
            try:
                texto = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            original = rel[:-3]
            titulo = original.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            filas = [(original, original.split("/")[0], pag, titulo, COMENTARIO.sub(" ", tx))
                     for pag, tx in trozos(texto) if len(COMENTARIO.sub(" ", tx).strip()) > 40]  # fmt: skip
            c.executemany("INSERT INTO t VALUES (?,?,?,?,?)", filas)
            n += len(filas)
            docs += 1
        c.commit()
        c.execute("INSERT INTO t(t) VALUES ('optimize')")
        c.commit()
    finally:
        c.close()
    try:
        os.replace(tmp, destino)
    except PermissionError as e:
        tmp.unlink(missing_ok=True)
        raise cli.ErrorUso(f"no se pudo reemplazar {destino}: está abierto por otro programa; ciérralo y vuelve a "
                           "indexar (el índice anterior quedó intacto)") from e  # fmt: skip
    print(f"documentos: {docs} | trozos: {n} | {destino}")
    return docs, n


def consulta_fts(q: str) -> str:
    """Frases entre comillas dobles y cada palabra entre comillas: nunca pasa operadores FTS crudos."""
    frases = [f for f in re.findall(r'"([^"]+)"', q) if re.search(r"\w", f)]
    resto = re.sub(r'"[^"]+"', " ", q)
    palabras = [w for w in re.findall(r"\w+", resto) if len(w) > 1]
    frases = [" ".join(re.findall(r"\w+", f)) for f in frases]
    return " ".join([f'"{f}"' for f in frases if f] + [f'"{w}"' for w in palabras])


def buscar(cfg: Config, q: str, *, top: int = 10, carpeta: str | None = None) -> list[Acierto]:
    db = _db(cfg)
    if not db.exists():
        raise cli.ErrorUso("no hay índice de búsqueda; primero usa: biblioteca.py indexar")
    consulta = consulta_fts(q)
    if not consulta:
        return []
    c = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        sql = ("SELECT ruta, pagina, snippet(t, 4, '«', '»', ' … ', 24), bm25(t, 0, 0, 0, 4.0, 1.0) AS s FROM t "
               "WHERE t MATCH ?" + (" AND carpeta = ?" if carpeta else "") + " ORDER BY s LIMIT ?")  # fmt: skip
        args = [consulta, *([carpeta] if carpeta else []), top]
        return [Acierto(r, int(p), " ".join(s.split())) for r, p, s, _ in c.execute(sql, args)]
    finally:
        c.close()


@cli.subcomando("indexar", "reconstruye el buscador (texto/buscador.sqlite) desde el espejo Markdown")
def _cmd_indexar(cfg: Config, args) -> int:
    indexar(cfg)
    return 0


def _args_buscar(p) -> None:
    p.add_argument("consulta", nargs="+", help='palabras; una frase exacta va entre comillas dobles')
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--carpeta", default=None, help="solo en esta carpeta de primer nivel")


@cli.subcomando("buscar", "busca en el texto de la biblioteca: documento, página y extracto", _args_buscar)
def _cmd_buscar(cfg: Config, args) -> int:
    aciertos = buscar(cfg, " ".join(args.consulta), top=args.top, carpeta=args.carpeta)
    for i, a in enumerate(aciertos, 1):
        print(f"{i:2d}. {a.ruta} | {'p. ' + str(a.pagina) if a.pagina else 's/p'}\n    {a.extracto}")
    if not aciertos:
        print("sin resultados")
    return 0
