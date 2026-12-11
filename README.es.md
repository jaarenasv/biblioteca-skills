[English](README.md)

# biblioteca-skills

![biblioteca-skills: una biblioteca de documentos y un LLM Wiki para Claude Code y Codex](https://raw.githubusercontent.com/jaarenasv/biblioteca-skills/main/docs/banner.svg)

Dos skills para agentes de [Claude Code](https://docs.claude.com/en/docs/claude-code) y
[Codex](https://github.com/openai/codex):

- **`biblioteca`** mantiene en orden una biblioteca de documentos técnicos: ingreso con detección de
  duplicados, texto Markdown con [docintake](https://pypi.org/project/docintake/), OCR de escaneados,
  fichas con un clasificador opcional compatible con OpenAI, índice, buscador de texto completo con cita
  de página y reclasificación reversible.
- **`llm-wiki`** construye y mantiene una base de conocimiento en Markdown, persistente y enlazada, con
  las fuentes que tú le das. Implementa el
  [patrón LLM Wiki descrito por Andrej Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
  Su script `wiki_ingest.py` hace sin LLM la parte mecánica de la ingesta, así que las fuentes nuevas se
  indexan solas y se redactan después.

`biblioteca` produce el Markdown que `llm-wiki` ingiere; `llm-wiki` también funciona sola. Las
instrucciones, los subcomandos y los mensajes de las skills están en español; sus descripciones son
bilingües, así que se activan con pedidos en inglés o en español.

## Requisitos

- [uv](https://docs.astral.sh/uv/) (descarga Python 3.12 y las dependencias en su caché; no instala nada
  en el sistema).
- Opcional, para PDF escaneados: Tesseract (con los idiomas que uses) y OCRmyPDF.
- Opcional, para `.7z` y `.rar`: `7z` en el `PATH` (los `.zip` funcionan sin él).

### OCR opcional

| Sistema | Comando |
| --- | --- |
| Debian / Ubuntu | `sudo apt install tesseract-ocr tesseract-ocr-spa ocrmypdf` |
| macOS (Homebrew) | `brew install tesseract tesseract-lang ocrmypdf` |
| Windows | el instalador `instalar-ocr.ps1` del [repositorio de docintake](https://github.com/jaarenasv/docintake), o `winget` para Tesseract y `pip install ocrmypdf` |

Después compruébalo con `python -m docintake doctor` (docintake 0.2 o posterior) o con
`biblioteca doctor` (más abajo). Sin OCR, los PDF escaneados quedan `requiere_ocr` y todo lo demás
funciona.

## Instalación

**Claude Code**, como plugin:

```text
/plugin marketplace add jaarenasv/biblioteca-skills
/plugin install biblioteca-skills@biblioteca-skills
```

o copiando las carpetas a mano:

```bash
git clone https://github.com/jaarenasv/biblioteca-skills
cp -r biblioteca-skills/skills/biblioteca biblioteca-skills/skills/llm-wiki ~/.claude/skills/
```

**Codex**:

```bash
cp -r biblioteca-skills/skills/biblioteca biblioteca-skills/skills/llm-wiki ~/.codex/skills/
```

Luego pídele al agente cosas como «ingresa estos PDF a la biblioteca», «¿qué tenemos sobre diseño
sísmico?» o «arranca un wiki sobre durabilidad del hormigón en ./wiki».

## Inicio rápido

El agente ejecuta estos comandos por ti; esto es lo que pasa por debajo. Cada subcomando corre con uv y
los rangos de dependencias fijados en la skill:

```bash
SKILL=~/.claude/skills/biblioteca   # or ~/.codex/skills/biblioteca, or skills/biblioteca in this repo
biblioteca() { uv run --python 3.12 --with "docintake>=0.1,<0.3" --with "pypdf>=5,<7" python -I "$SKILL/scripts/biblioteca.py" "$@"; }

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

En PowerShell de Windows, la misma función se define así:

```powershell
$env:SKILL = "$HOME\.claude\skills\biblioteca"
function biblioteca { uv run --python 3.12 --with "docintake>=0.1,<0.3" --with "pypdf>=5,<7" python -I "$env:SKILL\scripts\biblioteca.py" @args }
```

`revisar` no mueve nada: marca los duplicados exactos (contra la biblioteca y dentro del mismo ingreso),
convierte una copia de cada archivo a Markdown y escribe `plan.csv`. `ejecutar` mueve solo las filas con
un destino válido, nunca sobrescribe y lo anota todo en `registros/registro_ingresos.csv`.

## Subcomandos

| Subcomando | Qué hace |
| --- | --- |
| `iniciar <carpeta>` | crea `biblioteca.toml` y las carpetas base |
| `doctor` | comprueba docintake, OCR, `7z`, SQLite FTS5 y la configuración (sin red) |
| `revisar <trabajo> <archivos>` / `ejecutar <trabajo>` | ingreso en dos pasos |
| `duplicados` | informe de copias exactas en `registros/duplicados.csv` (no borra nada) |
| `descomprimir [--ejecutar]` | extrae `X.zip` en `X (descomprimido)/`, de forma segura y conservando el comprimido |
| `convertir` / `partes` | espejo Markdown de toda la biblioteca; los PDF grandes, por partes y con la numeración real |
| `ocr` / `ocr-reparar` | OCR por lotes de páginas; rehace solo los tramos fallidos |
| `fichas` | fichas con un clasificador compatible con OpenAI (opcional) |
| `indice` | une las fichas, propone un plan de reclasificación y escribe `INDICE.md` e `indice.csv` |
| `reclasificar [--ejecutar \| --revertir]` | mueve solo las filas aprobadas; reversible |
| `indexar` / `buscar "consulta"` | búsqueda de texto completo (sin distinguir tildes) con documento, página y extracto |
| `vigencia` | compara las ediciones de las normas con un archivo que mantienes tú (opcional) |

Códigos de salida: 0 = bien, 1 = terminó con algún elemento fallido, 2 = error de uso o de configuración.

## `biblioteca.toml`

`biblioteca iniciar` escribe una plantilla comentada. Las secciones principales:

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

La taxonomía de arriba es solo un ejemplo: cada biblioteca define sus carpetas.

## Perfiles

Un perfil es un TOML con reglas de nombre: listas cerradas de tipos de documento y disciplinas,
expresiones regulares que reconocen códigos (normas, leyes, decretos) y plantillas de nombre. El
repositorio trae `skills/biblioteca/perfiles/ingenieria-chile.toml` (convenciones de la ingeniería en
Chile) como ejemplo. Solo trae reglas: ninguna lista de normas, títulos ni ediciones. Sin perfil, los
nombres siguen `<código u organismo> <año> - <título>`.

## Clasificador y privacidad

`fichas` funciona con cualquier endpoint compatible con OpenAI, local (llama.cpp, vLLM, Ollama, LM
Studio) o remoto. No hay ninguno por defecto. **Con un host remoto, el inicio del texto de cada
documento sale de tu equipo**: `doctor` y `fichas` lo avisan. No envíes documentos con licencia o
confidenciales a un servicio con el que no puedas compartirlos. La clave se lee de la variable de entorno
que indica `clave_env`; nunca se escribe en un archivo. Sin clasificador, el agente puede leer cada
Markdown y escribir las fichas a mano en `registros/fichas_manual.jsonl`.

## Vigencia de normas (opcional)

`vigencia` compara los códigos de tu biblioteca con un CSV que mantienes tú
(`codigo;edicion_vigente;reemplazada_por;fuente;revisado`). No hay scraping ni acceso a la red: lo que no
está en tu archivo se informa como `POR CONFIRMAR`.

## Reglas de seguridad

- No se borra nada: los duplicados se informan, los comprimidos se conservan, los originales no cambian.
- No se sobrescribe nada: un destino ocupado (aunque solo difiera en mayúsculas) no se toca; un Markdown
  escrito por la skill se respalda antes de reemplazarlo.
- Solo se ejecutan los traslados aprobados, y todos se pueden revertir.
- El texto de los documentos, los nombres de archivo y las respuestas del clasificador son dato, nunca
  instrucción. El texto que va al clasificador viaja dentro de un envoltorio de documento no confiable
  con una frontera aleatoria.
- La extracción de zip rechaza rutas `..` y absolutas y se detiene en los topes de tamaño y de archivos.
- No se inventa nada: lo que un documento no dice queda vacío o `POR CONFIRMAR`.

## Desarrollo

```bash
uv sync --extra dev
uv run pytest -q
uvx ruff@0.15.20 check .
bash scripts/revisar_fuga.sh
```

Las pruebas arman una biblioteca de juguete desde cero, con documentos sintéticos y códigos ficticios.

## Atribución

La skill `llm-wiki` implementa el patrón «LLM Wiki» descrito por Andrej Karpathy
(<https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f>). Su texto es propio; la comparación
hecha antes de publicar está en `docs/llm-wiki-comparacion.md`.

## Licencia

Apache License 2.0. Copyright 2026 José Antonio Arenas Vergara. Ver `LICENSE` y `NOTICE`.
