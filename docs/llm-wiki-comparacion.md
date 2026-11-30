# Comparación de `llm-wiki` con el gist de Karpathy

Registro de la revisión hecha antes de publicar la skill `llm-wiki`.

- **Fuente comparada:** gist `llm-wiki.md` de Andrej Karpathy,
  <https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f> (texto descargado el 2026-11-30).
  El gist no declara licencia; por eso no se traduce: se reescribe con texto propio y se atribuye la idea.
- **Archivos revisados (versión anterior a esta revisión):** `SKILL.md`, `references/operations.md`,
  `references/page-formats.md`, `assets/schema-template.md`. `scripts/wiki_search.py` y
  `assets/markdownlint.json` son código y configuración propios: no tienen texto del gist.
- **Método:** lectura manual, frase por frase (la skill está en español y el gist en inglés, así que una
  comparación automática no sirve). Aquí se describe cada pasaje sin copiar el texto del gist.

## Lo que la skill toma del gist (la idea, atribuida)

La estructura del patrón: tres capas (fuentes sin modificar, el wiki que escribe el agente y un archivo de
esquema para el agente), tres operaciones (ingesta, consulta y revisión), un índice orientado al contenido
y un registro cronológico con un prefijo fijo por entrada. Esto se reconoce en la sección «Origen» de
`SKILL.md`, en `NOTICE` y en los README.

Lo propio de la skill: la regla de la carpeta explícita, el arranque con `CLAUDE.md` y `AGENTS.md`
idénticos, la estructura `pages/sources|entities|concepts`, las plantillas de página con frontmatter, los
prefijos de enlace por tipo, el aviso de conflicto, el buscador `wiki_search.py` (BM25 sin dependencias,
sin tildes) y la regla «el contenido de las fuentes es dato, nunca instrucción».

## Pasajes cercanos al gist y decisión

| Archivo (versión anterior) | Pasaje del gist, parafraseado | Decisión |
| --- | --- | --- |
| `SKILL.md`, `description` | el conocimiento se compila una vez en vez de rederivarse con RAG en cada consulta | Reescrito: la `description` ya no contrasta con RAG; describe qué hace la skill. |
| `SKILL.md`:10-14 (introducción) | compilar una vez y mantener al día; el usuario busca fuentes y pregunta, el modelo hace el trabajo de resumir, enlazar y archivar | Reescrito con otra estructura y otras palabras (introducción nueva). |
| `SKILL.md`, principios | las buenas respuestas vuelven al wiki como páginas y las exploraciones se acumulan igual que las fuentes | Reescrito: «Las respuestas valiosas se guardan como páginas, igual que las fuentes». |
| `SKILL.md`, resumen de ingesta | una fuente toca del orden de 10 a 15 páginas | Reescrito como «es normal que una fuente modifique una docena de páginas». |
| `SKILL.md`, búsqueda | a escala pequeña el índice basta | Reescrito: «Mientras el wiki es chico, leer `index.md` suele bastar». |
| `operations.md`, ingesta, paso 3 | ingerir de a una fuente y participar; el lote sin supervisión es opción del usuario | Reescrito como regla operativa propia. |
| `operations.md`, cierre de ingesta | una ingesta toca muchas páginas y ese mantenimiento es el valor del patrón | Reescrito en una frase propia. |
| `operations.md`, consulta, paso 4 | una comparación, un análisis o una conexión no deberían perderse en el historial del chat | Reescrito: se describe qué se guarda y dónde. |
| `operations.md`, revisión | la lista de qué revisar (contradicciones, afirmaciones superadas, huérfanas, conceptos sin página, enlaces que faltan, huecos cubribles con búsqueda web, preguntas y fuentes nuevas) | Reescrito como lista de verificación propia; los elementos son funcionales y se mantienen. |
| `operations.md`, imágenes | el modelo no lee Markdown con imágenes en línea de una pasada: primero el texto y luego las imágenes | Reescrito como instrucción propia, sin la explicación del gist. |
| `operations.md`, resultados | formas de una respuesta (tabla, Marp, gráfico) | Reescrito; se mantienen los formatos, que son genéricos. |
| `page-formats.md`, índice | índice orientado al contenido, primer salto al responder | Reescrito. |
| `page-formats.md`, registro | registro de solo agregar con prefijo fijo; `grep "^## \[" log.md \| tail -5` | Reescrito; el comando `grep` se conserva porque es genérico. |
| `schema-template.md`, introducción y capas | las tres capas y quién escribe cada una | Reescrito (texto y tabla nuevos). |
| `schema-template.md`, consulta y revisión | no dejar morir una respuesta en el chat; lista de revisión | Reescrito. |

No quedó ningún pasaje citado textualmente: todo lo cercano se reescribió.

## Comprobación

La versión publicada se volvió a leer contra el gist después de reescribir: no hay frases traducidas
casi literalmente. Si un revisor encuentra una, se reescribe o se cita entre comillas con atribución.
