# Changelog

## 0.1.0 - unreleased

(The date is set at publication.)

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

### Not included

- Conversion of legacy `.doc`, `.xls`, `.ppt` and old `.rtf` files. docintake reports them as
  `no_soportado`. A possible future addition is a `convertir --legado` option that uses LibreOffice
  (`soffice` in the `PATH`).
