# Plantillas de página del wiki LLM

Plantillas de cada tipo de página. Léelas al crear o editar páginas. Todos los archivos van en
kebab-case, con extensión `.md` y frontmatter YAML.

## Enlaces

- Entre páginas: `[[slug]]`. Para que se lean mejor, con prefijo según el tipo:
  `[[source:nombre]]`, `[[entity:nombre]]` y `[[concept:nombre]]`.
- A imágenes locales: ruta relativa, por ejemplo `![](../../raw/assets/figura.png)`.
- Conviene enlazar mucho. Un enlace a una página que todavía no existe es trabajo pendiente, no un
  error.

---

## Fuente: `pages/sources/<slug>.md`

```markdown
---
type: source
title: "<título de la fuente>"
author: "<autor o desconocido>"
url: "<url, si tiene>"
date_source: <fecha de publicación o desconocida>
date_ingested: <AAAA-MM-DD>
tags: [<etiqueta>, <etiqueta>]
raw: "raw/<archivo>"            # archivo de raw/ que originó la página (lo necesita la ingesta automática)
original: "raw/<archivo>.pdf"   # opcional: de qué archivo se convirtió raw:
ingesta: automatica             # opcional: la creó wiki_ingest.py
estado: pendiente-redaccion     # opcional: pendiente-redaccion | redactada
---
# <título>

**En breve:** dos o tres frases con lo esencial.

## Puntos clave
- Punto 1
- Punto 2

## Entidades y conceptos
- [[entity:...]]
- [[concept:...]]

## Citas
> "Cita textual útil." (ubicación o página)

## Notas y contradicciones
> [!warning] Conflicto con [[source:otra]]: <explicación> (solo si corresponde)
```

---

## Entidad: `pages/entities/<slug>.md`

```markdown
---
type: entity
name: "<nombre>"
category: <persona|organizacion|producto|lugar|otro>
tags: []
source_count: <n>
---
# <nombre>

Lo que el wiki sabe de esta entidad, en prosa y reuniendo todas las fuentes (no una lista por
fuente).

## Relaciones
- [[entity:...]]: <relación>
- [[concept:...]]: <relación>

## Fuentes
- [[source:...]]
```

---

## Concepto: `pages/concepts/<slug>.md`

```markdown
---
type: concept
name: "<concepto>"
tags: []
source_count: <n>
---
# <concepto>

Explicación reunida de todas las fuentes. Si hay posturas distintas, cada una con sus citas.

## Relacionado
- [[concept:...]]
- [[entity:...]]

## Fuentes
- [[source:...]]
```

---

## Síntesis: `synthesis.md`

```markdown
---
type: synthesis
updated: <AAAA-MM-DD>
source_count: <n>
---
# Síntesis: <tema>

Estado del conocimiento en prosa: qué se sabe, con cuánta seguridad, qué está en discusión y qué
falta. Se revisa cada vez que una ingesta lo cambia.

## Tesis actual
...

## Tensiones abiertas
- ...

## Preguntas pendientes
- ...
```

---

## Índice: `index.md`

Lista de todo lo que tiene el wiki, por tipo de página, con una línea por página. Se actualiza en cada
ingesta y es lo primero que se lee para responder mientras el wiki es chico.

```markdown
# Índice: <tema>

> <n> fuentes · <m> entidades · <k> conceptos · actualizado <AAAA-MM-DD>

## Síntesis
- [[synthesis]]: estado actual del wiki

## Fuentes
| Fuente | Resumen | Ingerida |
| --- | --- | --- |
| [[source:slug]] | una línea | AAAA-MM-DD |

## Entidades
- [[entity:slug]]: una línea

## Conceptos
- [[concept:slug]]: una línea

## Presentaciones y otros resultados
- [[deck:slug]]: una línea
```

---

## Registro: `log.md`

Solo se agregan entradas al final, en orden de fecha. Cada una empieza igual, para poder filtrarlas:
`grep "^## \[" log.md | tail -5` muestra las cinco últimas.

```markdown
# Registro

## [AAAA-MM-DD] ingest | <título de la fuente>
Páginas tocadas: [[source:...]], [[entity:...]], [[concept:...]].

## [AAAA-MM-DD] query | <pregunta>
Respondida; guardada como [[concept:...]].

## [AAAA-MM-DD] lint | <resumen>
<hallazgos principales>
```
