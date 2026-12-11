[Español](README.es.md)

# biblioteca-skills

![biblioteca-skills: a document library and an LLM Wiki for Claude Code and Codex](https://raw.githubusercontent.com/jaarenasv/biblioteca-skills/main/docs/banner.svg)

Two agent skills for [Claude Code](https://docs.claude.com/en/docs/claude-code) and
[Codex](https://github.com/openai/codex):

- **`biblioteca`** keeps a technical document library in order: intake with duplicate detection,
  Markdown text with [docintake](https://pypi.org/project/docintake/), OCR for scans, records ("fichas")
  from an optional OpenAI-compatible classifier, an index, full-text search with page citations and
  reversible reclassification.
- **`llm-wiki`** builds and maintains a persistent, interlinked Markdown knowledge base from the sources
  you provide. It implements the
  [LLM Wiki pattern described by Andrej Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
  Its `wiki_ingest.py` script does the mechanical part of ingestion without an LLM, so new sources can
  be indexed unattended and written up later.

`biblioteca` produces the Markdown that `llm-wiki` ingests; `llm-wiki` also works on its own. The skills'
instructions, commands and messages are in Spanish; their descriptions are bilingual, so they trigger on
requests in English or Spanish.

## Requirements

- [uv](https://docs.astral.sh/uv/) (it downloads Python 3.12 and the dependencies into its cache; nothing
  is installed system-wide).
- Optional, for scanned PDFs: Tesseract (with the languages you need) and OCRmyPDF.
- Optional, for `.7z` and `.rar`: `7z` in the `PATH` (`.zip` works without it).

### Optional OCR

| System | Command |
| --- | --- |
| Debian / Ubuntu | `sudo apt install tesseract-ocr tesseract-ocr-spa ocrmypdf` |
| macOS (Homebrew) | `brew install tesseract tesseract-lang ocrmypdf` |
| Windows | the `instalar-ocr.ps1` installer from the [docintake repository](https://github.com/jaarenasv/docintake), or `winget` for Tesseract plus `pip install ocrmypdf` |

Then check it with `python -m docintake doctor` (docintake 0.2 or later) or with `biblioteca doctor`
(below). Without OCR, scanned PDFs stay as `requiere_ocr` and everything else works.

## Install

**Claude Code**, as a plugin:

```text
/plugin marketplace add jaarenasv/biblioteca-skills
/plugin install biblioteca-skills@biblioteca-skills
```

or copy the folders by hand:

```bash
git clone https://github.com/jaarenasv/biblioteca-skills
cp -r biblioteca-skills/skills/biblioteca biblioteca-skills/skills/llm-wiki ~/.claude/skills/
```

**Codex**:

```bash
cp -r biblioteca-skills/skills/biblioteca biblioteca-skills/skills/llm-wiki ~/.codex/skills/
```

Then ask the agent things like "add these PDFs to the library", "what do we have on seismic design?" or
"start a wiki about concrete durability in ./wiki".

## Quick start

The agent runs these commands for you; this is what happens underneath. Every subcommand runs through
uv with the dependency ranges pinned in the skill:

```bash
SKILL=~/.claude/skills/biblioteca   # or ~/.codex/skills/biblioteca, or skills/biblioteca in this repo
biblioteca() { uv run --python 3.12 --with "docintake>=0.1,<0.4" --with "pypdf>=5,<7" python -I "$SKILL/scripts/biblioteca.py" "$@"; }

biblioteca iniciar my-library
cd my-library
mkdir -p inbox
cp /path/to/example.pdf inbox/
biblioteca revisar ../intake inbox
# open ../intake/plan.csv and fill the destino column, for example:
# destino: 01_NORMAS/NCh 9999-2001 - Example standard.pdf
biblioteca ejecutar ../intake
biblioteca indice
biblioteca indexar
biblioteca buscar "example"
```

On Windows PowerShell, define the same helper like this:

```powershell
$env:SKILL = "$HOME\.claude\skills\biblioteca"
function biblioteca { uv run --python 3.12 --with "docintake>=0.1,<0.4" --with "pypdf>=5,<7" python -I "$env:SKILL\scripts\biblioteca.py" @args }
```

`revisar` moves nothing: it flags exact duplicates (against the library and within the same intake),
converts a copy of each file to Markdown and writes `plan.csv`. `ejecutar` moves only the rows with a
valid destination, never overwrites, and logs everything in `registros/registro_ingresos.csv`.

## Subcommands

| Subcommand | What it does |
| --- | --- |
| `iniciar <folder>` | creates `biblioteca.toml` and the base folders |
| `doctor` | checks docintake, OCR, `7z`, SQLite FTS5 and the configuration (no network) |
| `revisar <work> <files>` / `ejecutar <work>` | two-step intake |
| `duplicados` | report of exact copies in `registros/duplicados.csv` (deletes nothing) |
| `descomprimir [--ejecutar]` | extracts `X.zip` to `X (descomprimido)/`, safely, keeping the archive |
| `convertir` / `partes` | Markdown mirror of the whole library; large PDFs in parts with real page numbers |
| `ocr` / `ocr-reparar` | OCR in page batches; redo only the failed ranges |
| `fichas` | records from an OpenAI-compatible classifier (optional) |
| `indice` | merges the records, proposes a reclassification plan and writes `INDICE.md` and `indice.csv` |
| `reclasificar [--ejecutar \| --revertir]` | moves only the approved rows; reversible |
| `indexar` / `buscar "query"` | full-text search (accent-insensitive) with document, page and excerpt |
| `vigencia` | checks standard editions against a file you maintain (optional) |

Exit codes: 0 = ok, 1 = finished with some failed items, 2 = usage or configuration error.

## `biblioteca.toml`

`biblioteca iniciar` writes a commented template. The main sections:

```toml
[rutas]                      # relative to this file
originales = "originales"    # the documents
texto = "texto"              # Markdown mirror, progress logs, search index
registros = "registros"      # records, plans, logs, backups
indice = "originales"        # INDICE.md and indice.csv
wiki = ""                    # an llm-wiki folder, optional

[taxonomia]
carpetas = ["01_NORMAS", "02_LEYES_DECRETOS_REGLAMENTOS", "03_MANUALES", "99_REVISAR"]
revisar = "99_REVISAR"       # what has no reliable record stays here

[perfil]
archivo = ""                 # naming conventions, e.g. "perfiles/ingenieria-chile.toml"

[clasificador]
url = ""                     # OpenAI-compatible endpoint, e.g. "http://127.0.0.1:8000/v1"
modelo = ""
clave_env = ""               # NAME of the environment variable that holds the key
```

The taxonomy above is only an example: each library defines its own folders.

## Profiles

A profile is a TOML file with naming rules: closed lists of document types and disciplines, regular
expressions that recognize codes (standards, laws, decrees) and name templates. The repository ships
`skills/biblioteca/perfiles/ingenieria-chile.toml` (Chilean engineering conventions) as an example. It
holds rules only: no lists of standards, titles or editions. Without a profile, names follow
`<code or organization> <year> - <title>`.

## Classifier and privacy

`fichas` works with any OpenAI-compatible endpoint, local (llama.cpp, vLLM, Ollama, LM Studio) or remote.
There is no default endpoint. **With a remote host, the beginning of each document's text leaves your
computer**: `doctor` and `fichas` warn about it. Do not send licensed or confidential documents to a
service you are not allowed to share them with. The key is read from the environment variable named in
`clave_env`; it is never written to a file. Without a classifier, the agent can read each Markdown file
and write the records by hand in `registros/fichas_manual.jsonl`.

## Standards currency (optional)

`vigencia` compares the codes in your library with a CSV you maintain
(`codigo;edicion_vigente;reemplazada_por;fuente;revisado`). There is no scraping and no network access:
anything not in your file is reported as `POR CONFIRMAR` (to be confirmed).

## Safety rules

- Nothing is deleted: duplicates are reported, archives are kept, the original files never change.
- Nothing is overwritten: an occupied destination (even one that differs only in letter case) is left
  alone; a Markdown file written by the skill is backed up before it is replaced.
- Only approved moves run, and every move can be reverted.
- Document text, file names and classifier answers are data, never instructions. Text sent to a
  classifier is wrapped in an untrusted-document envelope with a random boundary.
- Zip extraction rejects `..` and absolute paths and stops at size and file-count limits.
- Nothing is invented: what a document does not say stays empty or `POR CONFIRMAR`.

## Development

```bash
uv sync --extra dev
uv run pytest -q
uvx ruff@0.15.20 check .
bash scripts/revisar_fuga.sh
```

Tests build a toy library from scratch with synthetic documents and fictitious codes.

## Attribution

The `llm-wiki` skill implements the "LLM Wiki" pattern described by Andrej Karpathy
(<https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f>). Its text is original; see
`docs/llm-wiki-comparacion.md` for the comparison made before publishing.

## License

Apache License 2.0. Copyright 2026 José Antonio Arenas Vergara. See `LICENSE` and `NOTICE`.
