---
name: BriefCite AI
description: Tinta para trabajar con expedientes y fuentes verificables; rojo reservado para la alerta.
colors:
  paper: "#FAFAF8"
  paper-2: "#EFEFEA"
  surface: "#FFFFFF"
  ink: "#15171A"
  ink-2: "#4A4F57"
  ink-hover: "#2A2D32"
  rule: "#DEDED8"
  alert: "#9E3B2F"
  alert-tint: "#F6EBE8"
  verified: "#3E6650"
  warn: "#80612A"
  paper-3: "#F1F0EC"
  underline: "#B9B9B2"
  brand-dot: "#9E3B2F"
  bar: "#111214"
typography:
  display:
    fontFamily: "'Source Serif 4', Georgia, serif"
    fontSize: "1.86624rem"
    fontWeight: 650
    lineHeight: 1.2
  title:
    fontFamily: "'Source Serif 4', Georgia, serif"
    fontSize: "1.5552rem"
    fontWeight: 650
  subtitle:
    fontFamily: "'Libre Franklin', system-ui, sans-serif"
    fontSize: "1.296rem"
    fontWeight: 650
    lineHeight: 1.3
  reading:
    fontFamily: "'Source Serif 4', Georgia, serif"
    fontSize: "1.08rem"
    fontWeight: 400
    lineHeight: 1.6
  ui:
    fontFamily: "'Libre Franklin', system-ui, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 400
    lineHeight: 1.5
  xs:
    fontFamily: "'Libre Franklin', system-ui, sans-serif"
    fontSize: "0.75rem"
    lineHeight: 1.5
rounded:
  square: "0"
  control: "2px"
  sheet: "0.5rem"
spacing:
  space-1: "0.25rem"
  space-2: "0.5rem"
  space-3: "0.75rem"
  space-4: "1rem"
  space-5: "1.25rem"
  space-6: "1.5rem"
  space-7: "2rem"
  space-8: "3rem"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    typography: "{typography.ui}"
    rounded: "{rounded.control}"
    padding: "{spacing.space-3} {spacing.space-4}"
  button-primary-hover:
    backgroundColor: "{colors.ink-hover}"
    textColor: "{colors.surface}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "{spacing.space-3} {spacing.space-4}"
  button-secondary-hover:
    backgroundColor: "{colors.paper-2}"
    textColor: "{colors.ink}"
  button-danger:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "{spacing.space-3} {spacing.space-4}"
  button-text:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    padding: "{spacing.space-3} {spacing.space-4}"
  button-text-hover:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
  source-reference-pinned:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "1px 6px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "{spacing.space-3} {spacing.space-4}"
  case-tabs:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.square}"
    padding: "{spacing.space-3} 0"
  source-reference:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.square}"
    typography: "{typography.xs}"
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "{spacing.space-5}"
  contextual-source:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "{spacing.space-4}"
  attention:
    backgroundColor: "{colors.paper-3}"
    textColor: "{colors.ink}"
    rounded: "{rounded.square}"
    padding: "{spacing.space-4}"
---

# Design System: BriefCite AI

## Overview

**Creative North Star: "Tinta, con el rojo reservado para la alerta"**

La aplicación se lee como un código de trabajo anotado: la tinta sostiene el relato, la navegación y las referencias. El rojo aparece únicamente donde hace falta revisar algo; deja de competir con las operaciones habituales. La serif da continuidad a la lectura; la grotesca identifica las acciones, los datos y el aparato crítico. El blanco neutro, los filetes finos y la barra negra forman un entorno sobrio para el trabajo diario de un despacho.

El modo es **Operate**: la jerarquía ayuda a reconocer el expediente, leer su situación y comprobar una fuente conservando el lugar. La firma visual son las **referencias agrupadas por documento con la fuente citada en el margen, contextual**. Cada viñeta conserva su texto y su conjunto de citas; la referencia nombra la fuente y reúne sus páginas. La verificación se expresa con texto, icono y un verde reservado; la incertidumbre conserva su explicación y su fuente disponible.

Este documento registra la implementación existente. El frontmatter es la instantánea normativa para herramientas de diseño; su fuente de ejecución es `:root` en [style.css](frontend/src/style.css). Los quince tokens de color se mantienen en ese único origen CSS.

**Key Characteristics:**

- Lectura jurídica en serif y controles discretos en grotesca.
- Tinta para contenido, navegación y referencias; rojo reservado a alertas identificadas.
- Referencias bajo cada viñeta y una fuente contextual en el margen.
- Superficies planas y filetes finos con densidad de herramienta de trabajo.
- Navegación por teclado, objetivos táctiles e impresión de las fuentes.

## Colors

La paleta combina papel neutro y tinta oscura. El color semántico pertenece al estado, no a la navegación ni a la respuesta genérica al ratón.

| Token | Valor | Uso permitido |
| --- | --- | --- |
| `paper` | `#FAFAF8` | Fondo general e índice de lectura opaco. |
| `paper-2` | `#EFEFEA` | Hover secundario, selección de texto y resaltado neutro de fragmentos. |
| `paper-3` | `#F1F0EC` | Fondo neutro de Puntos de atención. |
| `surface` | `#FFFFFF` | Campos, paneles y diálogos; texto sobre fondos oscuros. |
| `ink` | `#15171A` | Contenido, enlaces, pestaña e índice activos, fijada verificada, foco, cursor y controles nativos. |
| `ink-2` | `#4A4F57` | Metadatos, referencias de expediente, referencias de fuente en reposo y acciones de texto. |
| `ink-hover` | `#2A2D32` | Hover principal, con texto blanco. |
| `rule` | `#DEDED8` | Separadores y contornos decorativos, nunca información por sí solos. |
| `underline` | `#B9B9B2` | Subrayado fino de enlaces y referencias en reposo. |
| `bar` | `#111214` | Barra de navegación global. |
| `alert` | `#9E3B2F` | Vencidos, fuentes sin verificar, requiere revisión y errores; siempre con texto e icono. |
| `alert-tint` | `#F6EBE8` | Fondo de error o aviso grave, cuando hace falta. |
| `warn` | `#80612A` | Vence pronto, cliente pendiente de respuesta, plazo no vencido sin verificar, resumen desactualizado y trámite suspendido. |
| `verified` | `#3E6650` | Solo «Verificada» y «Plazo verificado». |
| `brand-dot` | `#9E3B2F` | Única excepción ornamental: punto de BriefCite·AI, oculto a lectores de pantalla. |

**The Ink Rule.** Navegación, selección, enlaces y foco usan tinta. Solo lo que exige revisión inmediata usa `alert`, marcado de forma común con `data-tone="alert"`; el punto de la marca tiene su token propio. Una diferencia entre relatos no decide por sí sola una alarma: Puntos de atención es neutro; la afirmación sin verificar sí muestra su aviso.

**The Readable Rule.** Texto normal y controles mantienen al menos 4,5:1. El filete y el subrayado tenue son decorativos; el texto del enlace sigue teniendo contraste completo. El foco es tinta (2 px, offset 3 px), salvo en la barra negra, donde es blanco. No hay hover que introduzca `alert`.

Las parejas semánticas coinciden con la medición del boceto:

| Texto | Sobre `paper` | Sobre `paper-3` |
| --- | ---: | ---: |
| `alert` | 6,44:1 | 5,90:1 |
| `warn` | 5,49:1 | 5,03:1 |
| `verified` | 6,24:1 | 5,72:1 |

Otras parejas: tinta/papel (17,18:1), tinta secundaria/papel (7,89:1), tinta/papel secundario (15,57:1), tinta secundaria/papel secundario (7,15:1), superficie/tinta (17,96:1), superficie/hover principal (13,82:1), superficie/barra (18,74:1), alerta/lavado de alerta (5,76:1). El filete/papel (1,29:1) y el subrayado/papel (1,89:1) se limitan a decoración; el punto ornamental de marca/barra tiene 2,79:1 y no transmite información. Los valores exactos y la fórmula WCAG sRGB están en [contrast.json](docs/ink-only/contrast.json).

La alerta sobre tinta tiene solo 2,67:1. Por eso una **referencia fijada que contiene una cita sin verificar** conserva texto e icono de alerta sobre fondo neutro, con filete de tinta de 1 px; no adopta el relleno oscuro que quitaría legibilidad o escondería su estado. Las fijadas verificadas sí usan tinta sólida y texto blanco.

## Typography

**Display Font:** Source Serif 4, con Georgia y serif como alternativas.

**Body Font:** Source Serif 4 para relato, extractos y citas. Libre Franklin, con system-ui y sans-serif como alternativas, para navegación, formularios, metadatos y datos.

**Character:** La serif tiene la continuidad de un documento jurídico; la grotesca permite reconocer las operaciones sin competir con el relato. Referencias, fechas, cantidades y contadores usan cifras tabulares. Los títulos mantienen caja natural.

### Hierarchy

Los seis tamaños del frontmatter reproducen la escala fija de `:root`, de razón (1,2) y base (12 px): `xs`, `ui`, `reading`, `subtitle`, `title` y `display`. No se usa `clamp()` ni se calcula el tamaño con el ancho de pantalla. La raíz respeta el tamaño de fuente del navegador (100 %).

- **Display:** títulos principales y marca; Source Serif 4 con peso (650) e interlínea (1,2).
- **Title:** acceso y títulos de diálogo; Source Serif 4 con peso (650).
- **Subtitle:** cabeceras de interfaz; Libre Franklin con peso (650) e interlínea (1,3).
- **Reading:** texto documental; Source Serif 4 con peso (400), interlínea (1,6) y longitud de lectura limitada.
- **UI:** interfaz; Libre Franklin con peso (400) e interlínea (1,5); los botones suben a peso (600).
- **XS:** etiquetas breves, contadores y referencias. No sustituye al tamaño del relato.

El lector conserva las medidas locales existentes de (1,0625 rem) e interlínea (1,6), con apertura ejecutiva de (1,125 rem). Sus títulos de sección usan Source Serif 4 (1,25 rem, peso 600). La ficha usa el nombre del cliente en Source Serif 4 de peso (500), a (1,875 rem) y (1,5 rem) en móvil; los metadatos usan (0,875 rem). Las referencias de expediente usan tinta secundaria, peso (400), cifras tabulares y espaciado de (.01em); los títulos de actuación usan peso (500). Los títulos de sección mantienen sus medidas y pesos anteriores. Son ajustes de esos componentes, no pasos nuevos de la escala global. Los extractos OCR tienen un máximo de (72ch); el resumen, de (68ch).

Las dos familias son variables y están autoalojadas como WOFF2 en [frontend/public/fonts](frontend/public/fonts/). Source Serif 4 incorpora ejes `wght` (200–900) y `opsz` (8–60); Libre Franklin incorpora `wght` (100–900). Se cargan con `font-display: swap` y `font-synthesis: none`. Los archivos [SourceSerif4-OFL.txt](frontend/public/fonts/SourceSerif4-OFL.txt), [LibreFranklin-OFL.txt](frontend/public/fonts/LibreFranklin-OFL.txt) y [provenance.json](frontend/public/fonts/provenance.json) registran licencia SIL OFL 1.1, repositorio, commit, conversión y hashes. Las pantallas de la aplicación no solicitan fuentes a un CDN.

**The Fixed Scale Rule.** Reutilizar la escala fija y las medidas explícitas del componente; conservar una columna de lectura con interlínea generosa y cifras tabulares en los datos.

## Layout

El marco global centra el contenido hasta (86 rem), con gutters de (32 px) en escritorio y (16 px) en móvil. La barra superior es sticky y su interior llega a (90 rem), con altura mínima de (3,5 rem). El ritmo usa los ocho tokens `--space-1` a `--space-8` del frontmatter, filetes horizontales y grupos alineados. Todo contenedor con fondo o borde lleva espacio interior; las filas del panel y las celdas dejan (16 px) a cada lado. Panel, expedientes y documentos presentan filas homogéneas con separadores, sin cebra ni métricas ornamentales.

La ficha coloca primero el nombre del cliente en serif; debajo, referencia, materia, trámite, contraparte disponible y estado. El próximo hito tiene una línea propia bajo esos metadatos. Las migas preceden a la ficha y las tres pestañas —Resumen, Documentos y Seguimiento— siguen a la cabecera. El DTO actual no aporta contraparte: se muestra «Contraparte no registrada» hasta disponer de ese dato. La presentación conserva los documentos, las afirmaciones, las citas, sus identificadores y los contratos API existentes.

Con ancho de al menos (1200 px), el resumen tiene tres columnas: índice (10 rem), relato con máximo (68ch) y panel «Fuente citada» (15–20 rem), separadas por `--space-7`. Entre (1200–1350 px) el índice pasa a (9 rem) y el margen a (16 rem). El índice y el panel permanecen sticky por debajo de la cabecera medida; la sección activa refleja la posición de lectura. El panel limita su altura al espacio disponible en el viewport y desplaza su contenido internamente. Se mide su borde superior real al desplazar o redimensionar la página y al cambiar el lector: tanto en su posición inicial como al quedar fijo reserva `--space-4` antes del borde inferior de la ventana. La medida corresponde a una única caja contextual.

Cada viñeta tiene un renglón propio de referencias alineado con su texto y con poco espacio encima. Agrupa las citas por documento o fuente no documental, en orden de primera aparición, y reúne las páginas distintas en orden. Con cinco grupos o más muestra cuatro y un control «+N» que despliega el resto en el mismo renglón, permitiendo su salto natural. La viñeta es la unidad de relación: los datos no indican la posición de cada cita dentro de sus frases.

Por debajo de (1200 px) desaparece la columna marginal: activar una referencia abre el diálogo con todos los fragmentos del grupo para esa viñeta. El índice se vuelve una banda horizontal sticky con desplazamiento propio. La columna de lectura sigue centrada y limitada. Por debajo de (768 px), la navegación global ocupa una segunda fila, las tablas se reorganizan en grupos con etiquetas, la ficha coloca sus acciones en dos columnas y los relatos contrapuestos se apilan.

El plegado móvil comienza con la situación del asunto abierta y las demás secciones plegadas. Las decisiones explícitas se recuerdan en `localStorage` por expediente, versión y grupo móvil/escritorio; las preferencias de un grupo no pliegan el otro. Abrir una sección desde el índice la despliega, sitúa la lectura por debajo del header y lleva el foco a su título.

La impresión usa A4 y márgenes de (16 mm): muestra todas las secciones aunque estén plegadas, suprime navegación y controles e incluye la línea de referencias completa bajo cada viñeta y, al final de cada sección, los fragmentos agrupados por documento. El texto se compone a (11 pt) con interlínea (1,5); las fuentes impresas a (8,5 pt). Se conservan atribuciones, páginas y estados de verificación, sin depender de la selección del panel. Las referencias impresas van en negro; únicamente las no verificadas usan alerta.

## Elevation & Depth

La interfaz es plana: no usa sombras ni degradados. Papel y superficie separan el espacio de trabajo y los soportes; los filetes establecen grupos y la tipografía establece jerarquía. Los diálogos usan un velo con el color de barra y opacidad (0,65), sin desenfoque. La sensación de estado procede de la tipografía, los contornos y la selección en tinta; el lavado de alerta se limita a errores o avisos graves.

**The Flat Paper Rule.** Usar superficies planas y filetes; la referencia y su estado señalan la fuente consultada. La selección no cambia el fondo de la viñeta.

El movimiento sirve a los estados: los controles transicionan color, fondo y borde en (150 ms), con `cubic-bezier(.23, 1, .32, 1)`; la pulsación usa escala (0,97) en (150 ms). No se anima opacidad en el lector. Al salir del puntero se esperan (100 ms) antes de recuperar la fijada o el inventario, cancelables al entrar en otra referencia. `prefers-reduced-motion: reduce` elimina transiciones y animaciones y convierte la navegación de sección en desplazamiento inmediato.

## Shapes

Predominan rectángulos de esquinas rectas, filetes de (1 px) y alineación tipográfica. Los controles y diálogos de escritorio suavizan apenas sus esquinas (2 px). Las pestañas y las referencias en reposo conservan radio cero; la selección de pestaña se expresa con un subrayado de (2 px). La referencia fijada usa (2 px) de radio y padding de (1×6 px). El diálogo de cita móvil redondea solo sus esquinas superiores (0,5 rem). Los puntos de la cronología son pequeños círculos funcionales. No se usan bordes laterales de color de más de (1 px).

Los iconos son SVG locales de trazo monocromo, heredando `currentColor`, con `viewBox` (24×24), trazo (1,7), extremos y uniones redondeados. Su tamaño habitual es (18 px). Los iconos decorativos están ocultos a la tecnología asistiva; el control conserva su nombre accesible. La marca actual es tipográfica: «BriefCite·AI», con el punto rojo ornamental.

## Components

### Buttons

Botones de operación de tamaño contenido y etiqueta explícita. El principal combina superficie sobre tinta; el secundario, tinta sobre superficie con filete. Las acciones destructivas usan los mismos controles neutros: el aviso está en la confirmación. Las acciones de texto y los botones de icono son transparentes y usan tinta secundaria. El padding general es `--space-3` vertical y `--space-4` horizontal (12 y 16 px); sus dimensiones y colores base están en el frontmatter.

El objetivo mínimo es (44 px) de alto; el botón de icono ocupa (44×44 px). Cada variante define su hover: principal con `ink-hover` y texto blanco; secundario con fondo `paper-2`, texto y borde `ink`; acción de texto con `ink`, subrayado de (1 px), offset de (3 px) y sin caja ni fondo. Las acciones de texto parten de `ink-2` en reposo, incluidas «Anular», «Cerrar» y el plegado del resumen. Los enlaces usan tinta con subrayado tenue de (1 px) y offset de (3 px); en hover el subrayado pasa a tinta. Las referencias usan tinta secundaria, tinta en vista previa y selección oscura solo si están verificadas. Ningún hover de operación introduce rojo. La pulsación reduce la escala a (0,97). Los controles deshabilitados usan tinta secundaria sobre filete, con cursor de no disponibilidad. El foco visible global es un contorno de tinta de (2 px), separado (3 px). En la barra superior el anillo es blanco, con el mismo contraste completo sobre la barra negra.

La barra del resumen agrupa metadatos a la izquierda y operaciones a la derecha, con (12 px) entre controles. Desde (768 px) permanece fija bajo la cabecera sobre papel opaco: su altura medida, más (12 px), desplaza el índice y el panel para que no se solapen. En móvil conserva el flujo normal y el índice horizontal permanece fijo con fondo papel y filete inferior. Las acciones de la ficha y del seguimiento dejan al menos (8 px) entre botones.

### Listas del seguimiento

Actuaciones, vencimientos y esperas abiertos se presentan sin la etiqueta «Abierta». Los cerrados quedan al final de su sección en «Cerradas (N)», plegado por defecto, con estado y fecha real de cierre en tinta secundaria. Si falta esa fecha se muestra solo el estado. Los vencidos abiertos conservan texto e icono de alerta; los cerrados no muestran urgencia.

Las operaciones se alinean con el título, a la derecha y en una fila sin partir etiquetas: principal secundario primero y «Anular» como acción de texto después. En móvil pasan debajo del contenido, a la izquierda. Entre (768–1439 px) las secciones de trabajo forman una sola columna para dar espacio a tres controles de vencimiento; desde (1440 px) recuperan las dos columnas. Sin comunicaciones pendientes, el historial no muestra «Registrar respuesta».

### Inputs / Fields

Campos blancos con contorno de tinta secundaria (1 px), radio de control y altura mínima (44 px). La etiqueta permanece visible; la ayuda y el placeholder usan tinta secundaria. El foco emplea el mismo contorno de tinta global. Formularios en dos columnas pasan a una columna en móvil. Los errores incluyen texto e icono y se marcan como alerta; no dependen del color.

### Navigation

La navegación global se lee sobre la barra negra; la ubicación activa usa superficie y peso fuerte. Las migas permiten volver al listado. Las pestañas de la ficha tienen altura mínima (48 px), estado activo en tinta, peso (650) y filete inferior de (2 px). Ofrecen semántica `tablist`/`tab`/`tabpanel`, selección accesible y navegación mediante flechas, Home y End. El índice del resumen señala la sección con `aria-current="location"` y mantiene objetivos de (44 px).

### Referencias agrupadas

Una referencia es un botón por documento o fuente no documental, en Libre Franklin pequeña y tinta secundaria con subrayado tenue: «DOC-06, pp. 1–2», «Seguimiento» o «Expediente». Las citas repetidas del mismo documento y página se representan una vez en la etiqueta. Una fuente con alguna cita no verificada lleva texto e icono de alerta y peso (600); el nombre accesible explica páginas, número de citas y verificación, por ejemplo «Fuente: DOC-06, páginas 1 y 2, 3 citas verificadas».

Los fragmentos distintos de una misma página siguen disponibles en la consulta. Si se repite exactamente fuente, página y texto, el fragmento y su recuento se muestran una vez; una comprobación fallida conserva el aviso aunque otra copia figure verificada. Esta deduplicación es de presentación y conserva las citas guardadas.

La etiqueta conserva la altura de su renglón tipográfico; un pseudo-elemento transparente amplía el objetivo a (44×44 px) sin aumentar la separación visual entre renglones. Los separadores quedan unidos al grupo anterior y no abren un renglón. Cuando se solapan áreas transparentes, el puntero elige primero el renglón visible más cercano en vertical y después la etiqueta más cercana en horizontal; la activación mediante teclado conserva su botón. Las áreas táctiles se comprueban mediante clics reales para que cada etiqueta active su propia referencia. Las referencias conservan el foco visible y comparten la respuesta de pulsación de los botones. La línea se sitúa bajo el texto de la viñeta en todos los anchos.

### Cards / Containers

Los paneles agrupan mediante fondo de superficie, filete completo (1 px) y espacio de panel. Las secciones del expediente y del lector descansan sobre el papel con separadores, fondo transparente y espacio vertical. «Próximos hitos», «Esperando» y «Sin siguiente actuación» comparten fondo transparente y filetes; sus filas y cabeceras dejan espacio interior y los estados mantienen su columna antes del borde. La carga de documentos sigue esa misma disposición abierta entre filetes horizontales. Las filas de documentos y expedientes preservan información y acciones; el hover de tabla usa papel. Los estados vacíos y errores explican qué sucede y ofrecen la acción existente cuando procede.

### Fuente citada

Sin selección, el panel muestra «Documentos citados en este resumen»: primero los documentos en orden natural (DOC-01, DOC-02…), después las fuentes no documentales, con número de citas, número de páginas y aviso de revisión cuando corresponda. Este orden solo afecta al inventario; las referencias de cada viñeta mantienen el de primera aparición. Termina con «Selecciona una referencia para ver el fragmento citado». El panel y el índice horizontal conservan barras de desplazamiento visibles y finas, en color filete sobre fondo transparente.

Hover o foco en una referencia muestra ese documento para esa viñeta, aunque haya otra fijada: nombre, páginas, todos sus fragmentos separados por filetes, estado de cada cita y «Abrir documento». La prioridad es puntero, foco y selección fijada, en ese orden. Al salir de una vista previa se recupera la fijada o, si no existe, el inventario. El clic fija la nueva referencia; «Cerrar» o Escape eliminan las selecciones. El panel identifica «Fijada» o «Vista previa · clic para fijar» y «Citado en:» con el título de la sección.

La viñeta no cambia de fondo. La referencia fijada verificada lleva tinta sólida y texto blanco con padding de (1×6 px); la referencia en vista previa lleva tinta y subrayado de (2 px). Una fijada sin verificar conserva texto de alerta sobre fondo neutro y un filete de tinta para cumplir el contraste. Puntos de atención conserva su fondo propio, independiente de cualquier selección. El panel contextual conserva un único espacio estable en el margen.

### Puntos de atención y cronología

Puntos de atención usa papel terciario (`paper-3`) y filete neutro de (1 px). Las diferencias se muestran con «Según el cliente / Según la entidad» cuando el contenido permite esa atribución, conservando ambos relatos y las mismas fuentes. Las afirmaciones se muestran una sola vez en la lectura. La cronología alinea fechas tabulares con el relato y un filete fino. Los avisos comprensibles de revisión siguen visibles para el abogado; los diagnósticos y códigos técnicos solo aparecen para ADMIN.

### Diálogo de fuente

Por debajo de (1200 px), la referencia abre un `<dialog>` nativo con título y descripción accesibles: mantiene el foco dentro de la ventana, responde a Escape y devuelve el foco al control de origen al cerrar. Muestra el documento y las páginas del grupo, todos los fragmentos citados en esa viñeta, su estado individual y el enlace al original cuando existe. «Abrir documento» sustituye temporalmente ese diálogo por el detalle de página; cerrarlo devuelve al grupo, con una sola ventana modal abierta. La consulta del documento conserva los bloques OCR por página y el resaltado del fragmento con papel secundario, sin rojo de selección.

En móvil es una hoja inferior de (94dvh), con cuerpo desplazable, esquinas superiores suaves y zona segura inferior. «Volver al resumen» permanece accesible al pie con altura mínima (48 px). Se preserva la lectura del documento completo disponible en la página, las fuentes de seguimiento y los estados de carga o error existentes.

## Do's and Don'ts

### Do:

- **Do** conservar la paleta de `:root` y vincular los ejemplos a sus variables CSS.
- **Do** colocar el nombre del cliente antes de los metadatos y mantener la jerarquía tipográfica de lectura e interfaz.
- **Do** conservar documento, página, fragmento y estado de cada cita, junto con su área táctil y foco visible.
- **Do** agrupar las referencias por documento en orden de primera aparición y mantener todas las citas disponibles en la fuente contextual.
- **Do** usar los tokens de espacio y dejar margen interior en todo contenedor con fondo o borde.
- **Do** representar verificación e incertidumbre con texto e icono además del color.
- **Do** mantener plegado por contexto, navegación de teclado, movimiento reducido y fuentes al final de cada sección impresa.
- **Do** registrar licencia y procedencia de fuentes y capturas; identificar los fixtures ficticios y los datos demo autorizados en las evidencias visuales, sin incorporar los JSON privados al repositorio.

### Don't:

- **Don't** introducir degradados, sombras, bordes laterales de color de más de 1 px, cejas de encabezado, cebra o sparklines.
- **Don't** añadir otros acentos, aplicar verde a confirmaciones generales ni usar ámbar como decoración.
- **Don't** usar `clamp()` ni sustituir las fuentes autoalojadas por peticiones a un CDN.
- **Don't** inventar contraparte, citas, clientes, métricas, testimonios, certificaciones o contenido jurídico para completar una composición.
- **Don't** alterar afirmaciones, fuentes o contratos API para adaptar el contenido a la maqueta.
- **Don't** mostrar diagnósticos técnicos de ADMIN a LAWYER ni ocultar las explicaciones de revisión que necesita el abogado.
- **Don't** incorporar fotografías, ilustraciones generadas o rasters decorativos: la interfaz usa texto, filetes e iconos SVG locales.
