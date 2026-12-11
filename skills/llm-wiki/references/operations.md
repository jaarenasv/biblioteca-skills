# Operaciones del wiki LLM: guía detallada

Contenido:

- [Ingesta de una fuente](#ingesta)
- [Ingesta automática](#ingesta-automática)
- [Consulta](#consulta)
- [Revisión (lint)](#revisión)
- [Fuentes que no son texto](#fuentes-que-no-son-texto)
- [Resultados para guardar](#resultados-para-guardar)

Léelo al ejecutar una operación concreta. Las plantillas de página están en
[page-formats.md](page-formats.md).

---

## Ingesta

Se activa con «ingiere X», «procesa esta fuente» o cuando el usuario deja un archivo en `raw/` y pide
incorporarlo.

1. **Ubicar la fuente** en `raw/`. Si el usuario dio una URL, primero se guarda su contenido en `raw/`
   (ver [fuentes que no son texto](#fuentes-que-no-son-texto)).
2. **Leerla entera**, empezando por el texto. No se resume lo que no se leyó.
3. **Acordar con el usuario** qué destacar (dos a cuatro puntos) antes de escribir. La forma por
   defecto es una fuente a la vez y con el usuario presente; varias fuentes seguidas y sin revisión,
   solo si él lo pide.
4. **Página de la fuente**: `pages/sources/<slug>.md` con su plantilla; el slug, en kebab-case a partir
   del título. Lleva siempre `raw: "raw/<archivo>"`: es lo que usa la ingesta automática para no
   repetir una fuente.
5. **Entidades y conceptos**: para cada uno que la fuente trate, abrir su página o crearla si falta, y
   reescribir su resumen para que incluya lo nuevo junto con lo anterior. Agregar `[[source:<slug>]]`
   a su lista de fuentes.
6. **Contradicciones**: si la fuente nueva contradice algo ya escrito, dejar las dos afirmaciones con
   un aviso `> [!warning] Conflicto` que cite ambas fuentes. Lo anterior no se borra.
7. **Síntesis**: revisar `synthesis.md` si la fuente cambia, confirma o matiza la tesis.
8. **Índice**: agregar a `index.md` la fuente y las páginas nuevas, cada una con un resumen de una
   línea.
9. **Registro**: anotar en `log.md` `## [AAAA-MM-DD] ingest | <título>` y una o dos líneas con las
   páginas tocadas.

Que una sola ingesta modifique muchas páginas es lo esperable: ese mantenimiento es lo que hace útil
al wiki.

---

## Ingesta automática

`tools/wiki_ingest.py` (ver SKILL.md) hace sin LLM los pasos mecánicos de la ingesta y deja la página
de la fuente con `ingesta: automatica` y `estado: pendiente-redaccion`.

**Excepción al paso 3:** el modo desatendido no acuerda con el usuario qué destacar. Ese acuerdo se
hace al completar la ingesta, si el usuario está presente; si no, el agente elige y lo dice en el
registro.

Para completar una fuente pendiente:

1. **Leer la fuente entera** (`raw:` en el frontmatter; `original:` dice de qué archivo se convirtió).
2. **Redactar** en su página «En breve», «Puntos clave», «Citas» y «Notas y contradicciones»,
   reemplazando cada `_pendiente de redacción._`. Se conservan «Contenido», «Términos clave», los
   enlaces y los campos `raw:` y `original:`.
3. **Entidades y conceptos** (paso 5 de la ingesta): el script ya les agregó la fuente; falta integrar
   lo nuevo en su prosa y crear las páginas de los enlaces que todavía no existen y valgan la pena.
4. **Contradicciones y síntesis** (pasos 6 y 7).
5. Cambiar a `estado: redactada`, reemplazar en `index.md` el «pendiente de redacción» por el resumen
   de una línea y anotar `## [AAAA-MM-DD] ingest | <título> (completa ingest-auto)`.

Una fuente pendiente ya sirve para buscar y citar; completarla es opcional y puede esperar.

---

## Consulta

Se activa con cualquier pregunta sobre lo que contiene el wiki.

1. **Buscar**: `python tools/wiki_search.py "<consulta>" --dir . --top 8`. En un wiki chico puede bastar
   con leer `index.md`.
2. **Leer** las mejores páginas y seguir sus `[[enlaces]]` cuando haga falta.
3. **Responder con citas** a las páginas de fuente (`[[source:...]]`), separando lo que dicen las
   fuentes de lo que se deduce.
4. **Guardar lo que valga la pena**: si la respuesta es una comparación, un análisis o una relación
   nueva entre temas, se convierte en página (por lo general en `pages/concepts/`), se enlaza desde las
   páginas relacionadas y desde `index.md`, y se anota `## [AAAA-MM-DD] query | <pregunta>` en el
   registro.
5. Si la pregunta deja ver un hueco (un concepto sin página, un dato que falta), proponerlo como
   ingesta o búsqueda pendiente.

---

## Revisión

Se activa con «revisa el wiki», «health-check» o, por iniciativa propia, cada cierto número de
ingestas. Se informa; los cambios grandes de estructura se hacen solo con el visto bueno del usuario.

Qué mirar:

- contradicciones que todavía no estén marcadas;
- afirmaciones que una fuente más nueva dejó atrás;
- páginas a las que no enlaza ninguna otra (búscalas con `wiki_search.py` o en `index.md`);
- temas que aparecen en varias páginas y no tienen la suya;
- páginas relacionadas que no se enlazan entre sí;
- datos que faltan y que una búsqueda web podría completar (se propone y se pregunta antes);
- preguntas que valdría la pena investigar y fuentes que convendría conseguir;
- fuentes que siguen en `estado: pendiente-redaccion`.

Se cierra con `## [AAAA-MM-DD] lint | <resumen>` en el registro.

---

## Fuentes que no son texto

Las fuentes las elige el usuario y no siempre son texto plano.

- **Páginas web**: guardar su contenido en `raw/` como Markdown antes de ingerir (descarga o texto
  pegado) y anotar la URL en el frontmatter de la página de la fuente.
- **PDF**: leer por rangos de páginas; en los largos, por bloques, actualizando la síntesis a medida que
  se avanza. La skill `biblioteca` entrega el Markdown de cada PDF con las páginas marcadas.
- **Imágenes y diagramas**: guardarlas en `raw/assets/`. Primero se lee el texto de la fuente y después,
  aparte, cada imagen que importe; en la página de la fuente se cita su ruta local.

---

## Resultados para guardar

Una respuesta o una revisión puede tomar varias formas, y las que sirven más de una vez se guardan:

- **tablas comparativas**, dentro de una página de concepto;
- **presentaciones Marp**: un `.md` con `marp: true` en el frontmatter, en `pages/decks/`;
- **gráficos**: el PNG en `pages/assets/`, enlazado desde la página, junto al script que lo genera.

Lo que resume conocimiento del wiki y se volverá a usar, se guarda y se enlaza; un cálculo de una vez,
no.
