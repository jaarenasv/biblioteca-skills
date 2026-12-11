# Changelog

## Unreleased

### Changed

- Accept docintake 0.3 (`docintake>=0.1,<0.4`). The skills only use `convertir`, `Limites`,
  `como_dato`, `ocr_disponible`, `Procedencia` and `Resultado`, which 0.3 keeps unchanged.

## 0.1.0 - 2026-12-11

First public release.

### Added

- `biblioteca` skill: a single command-line program (`scripts/biblioteca.py`) configured by a
  `biblioteca.toml` at the library root, with the subcommands `iniciar`, `doctor`, `revisar`, `ejecutar`,
  `duplicados`, `descomprimir`, `convertir`, `partes`, `ocr`, `ocr-reparar`, `fichas`, `indice`,
  `reclasificar`, `indexar`, `buscar` and `vigencia`.
- Naming profiles; `perfiles/ingenieria-chile.toml` as an example (rules only, no data).
- Optional classifier: any OpenAI-compatible endpoint, with a warning when the host is not local.
- `llm-wiki` skill, an implementation of Andrej Karpathy's LLM Wiki pattern, with an accent-insensitive
  local search script.
- `llm-wiki`: `wiki_ingest.py`, an LLM-free ingestion script (standard library only) that creates the
  source page, links existing entities, concepts and standard codes, and updates the index and log,
  leaving the page as `pendiente-redaccion` for an agent to write up later. Idempotent and lock-guarded
  for cron; converts PDF/DOCX through docintake when it is installed.

### Not included

- Conversion of legacy `.doc`, `.xls`, `.ppt` and old `.rtf` files. docintake reports them as
  `no_soportado`. A possible future addition is a `convertir --legado` option that uses LibreOffice
  (`soffice` in the `PATH`).
