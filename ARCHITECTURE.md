# Arquitectura de AlGrano

## Objetivo

Convertir la URL de un vídeo en un resumen breve que permita decidir qué fragmentos merece la pena ver, y en un resumen desarrollado que explique el contenido sin necesidad de verlo. Cada punto importante debe poder comprobarse en un momento concreto del vídeo.

El MVP es una CLI local para vídeos individuales de YouTube con subtítulos accesibles. Aceptará subtítulos manuales y automáticos, conservará la transcripción y redactará el resumen en español. La primera integración de IA fue Codex CLI con una cuenta autenticada; ahora hay varias (Codex CLI, Claude Code y Antigravity), elegibles por configuración o con `--harness`. La fase 2 ampliará el flujo a canales completos. La transcripción de audio con Whisper y otras plataformas quedan para después de validar el flujo. Ya existe una interfaz web local (`uv run algrano ui`), descrita en [Interfaz web](#interfaz-web).

## Interfaz prevista

```sh
uv run algrano 'https://www.youtube.com/watch?v=VIDEO_ID'
uv run algrano 'https://youtu.be/VIDEO_ID' --lang en --refresh-summary
```

- Aceptar URL HTTP o HTTPS de un vídeo de YouTube, incluidas las formas `watch?v=` y `youtu.be`. Normalizar a un ID de vídeo validado y construir una URL canónica. Procesar un solo vídeo incluso si la URL incluye parámetros de lista.
- `--lang` selecciona el idioma de la pista. Por defecto, buscar español y luego inglés. Para cada idioma, preferir una pista manual a una automática y considerar las variantes regionales. Si falta una pista compatible, mostrar los idiomas disponibles. El idioma de la pista es independiente del idioma del resumen.
- `--refresh-summary` vuelve a generar el resumen usando la transcripción guardada para esa pista.
- Imprimir en la salida estándar la ruta del resumen. Usar la salida de error para progreso y diagnósticos. Devolver un código distinto de cero si falla una etapa.

## Flujo

### 1. Obtener la pista

Usar `yt-dlp` para consultar el título, el nombre e ID del canal y las pistas sin descargar el vídeo, y después pedir solo los subtítulos de la pista elegida. Para YouTube, empezar por el formato JSON3 y verificar su disponibilidad al consultar las pistas. Guardar el original e identificar si es manual o automático. Cuando falten subtítulos, indicar el motivo y terminar.

### 2. Normalizar la transcripción

Transformar el JSON3 de YouTube en segmentos ordenados con un ID estable dentro de la pista, un inicio en milisegundos y el texto. Eliminar segmentos vacíos y reconocer las líneas que los subtítulos automáticos vuelven a mostrar al actualizar la ventana de texto. Conservar repeticiones que formen parte del discurso. Guardar el idioma, origen de la pista, título, ID del vídeo y URL canónica junto a los segmentos.

### 3. Generar y validar el resumen

Invocar el harness elegido como subproceso, con un esquema JSON para la respuesta. El prompt incluye segmentos numerados, pide una idea central, un resumen desarrollado de tres a seis párrafos en el orden del vídeo (argumentos, datos y conclusiones), hasta cinco puntos clave y ejemplos concretos cuando estén presentes. Pide IDs de segmento para respaldar los puntos y ejemplos y que el modelo atribuya al vídeo sus afirmaciones.

Cada harness es un adaptador en `src/algrano/harnesses/`, con su propio comando:

- Codex: `codex exec` con sandbox de solo lectura (`-s read-only`), el prompt por entrada estándar y `--output-schema`. [Modo no interactivo de Codex](https://developers.openai.com/codex/noninteractive) · [Autenticación](https://developers.openai.com/codex/auth)
- Claude Code: `claude -p --output-format json --json-schema ... --tools ""`, sin herramientas ni sesión persistente. El prompt va por entrada estándar y se lee `structured_output`.
- Antigravity: `agy --print=<prompt> --output-format json --json-schema <ruta> --mode plan`. Se lee `structured_output`.

Todos se ejecutan en un directorio temporal fuera del repositorio, sin intérprete de comandos y con un tiempo límite, y usan la sesión autenticada existente de cada CLI. Delimitar la transcripción como contenido del vídeo y tratar cualquier instrucción incluida en ella como datos.

Los segmentos enviados se procesan según el harness: con Codex, en OpenAI; con Claude Code, en Anthropic; con Antigravity, en Google y, según el modelo elegido, en el proveedor de ese modelo.

El harness, el modelo, el esfuerzo de razonamiento (`-c model_reasoning_effort=...` en Codex) y el tiempo límite se resuelven con una configuración en capas: `algrano.toml` < `.env` < variables de entorno < flags del comando. Si no se indica modelo ni esfuerzo, se usan los valores por defecto de cada CLI.

Para vídeos que excedan el presupuesto de entrada, dividir por límites de segmento, extraer puntos y resúmenes parciales con sus IDs por bloque y sintetizar esos resultados en una segunda pasada, que fusiona los resúmenes parciales en el resumen desarrollado. Conservar los IDs originales para que los enlaces sigan apuntando al vídeo completo.

Validar el resultado y rechazar las referencias a segmentos inexistentes. Generar los enlaces en Python usando la URL canónica y los segundos de inicio del segmento. Comprobar la correspondencia entre afirmación y fragmento durante las pruebas de calidad.

### 3b. Clasificar

Tras validar el resumen, una llamada aparte al harness activo asigna al vídeo una categoría y de 3 a 8 etiquetas. Clasifica a partir de `summary.json`, no de la transcripción, con el mismo esquema JSON estricto y los mismos adaptadores; los datos viajan al mismo proveedor que el resumen. El prompt incluye la idea central, el overview y los puntos clave, delimitados como datos; las categorías existentes numeradas; la categoría habitual del canal como pista, con su proporción; y el vocabulario de etiquetas de la biblioteca. Pide encajar el vídeo en una categoría existente y solo proponer una nueva si ninguna sirve y tiene la amplitud de las existentes. Indica también si el vídeo encaja con el canal (`habitual`, `excepcion` o `sin_referencia`).

La categoría habitual sale de los últimos 10 vídeos clasificados del canal, salvo que `canal.json` fije `category`. Como cada vídeo se analiza igual, una temática nueva aparece como excepción, y si de los últimos 5 vídeos al menos 3 son excepciones con la misma categoría se marca un posible cambio de temática.

Python valida la respuesta: reasigna a una categoría existente las nuevas equivalentes (mismo slug, contención o similitud ≥ 0,85), normaliza las etiquetas con slugify, aplica los alias de configuración, elimina duplicados y recorta a `max_tags`. Una respuesta inválida se rechaza. Un `ProviderError` se registra y el vídeo se conserva sin clasificar; `ProviderUnavailableError` detiene el lote, como en el resumen.

Las ediciones manuales (`source = manual`) no se sobrescriben salvo con `--force`. `--refresh-labels` vuelve a clasificar sin regenerar el resumen, y `--no-labels` o `[labels] enabled = false` omiten el paso.

### 4. Guardar el resultado

Guardar los resúmenes directamente en una carpeta con el nombre del canal convertido en slug. El nombre de cada Markdown se obtiene del título del vídeo. Por ejemplo, «Mi Canal» y «Vídeo guay de IA» producen `output/mi-canal/video-guay-de-ia.md`.

```text
output/
  .algrano/
    taxonomy.json
  mi-canal/
    video-guay-de-ia.md
    .algrano/
      canal.json
      catalog.json
      video-guay-de-ia/
        video.json
        labels.json
        es-manual/
          subtitles.json3
          transcript.json
          video-guay-de-ia.md
```

`taxonomy.json` lista las categorías de la biblioteca. `labels.json` guarda la categoría, las etiquetas, el encaje con el canal y el motivo de cada vídeo; cada entrada de `catalog.json` copia la categoría y las etiquetas. La cabecera del Markdown añade las líneas «Categoría» y «Etiquetas», y `_indice.md` incluye una columna de categoría y los avisos de cambio de temática.

Convertir los nombres a minúsculas, quitar las tildes y unir las palabras con guiones. Guardar los IDs de YouTube y los slugs asignados en los metadatos locales para reutilizar las rutas al cambiar un título o el nombre del canal. Si dos canales o dos vídeos del mismo canal generan el mismo slug, asignar al segundo un sufijo numérico estable, como `video-guay-de-ia-2.md`. Si el nombre no genera un slug válido, usar `canal` o `video` con la misma regla de colisiones.

Crear el Markdown con título, enlace al vídeo, idioma y origen de la pista, idea central, resumen desarrollado, puntos clave y ejemplos disponibles. Un `summary.json` anterior sin `overview` se sigue cargando; la sección se omite y la CLI sugiere `--refresh-summary` para regenerarlo. Señalar cuándo la pista es automática. Guardar las transcripciones y los resúmenes por pista en `.algrano/` para reutilizarlos en ejecuciones posteriores. El Markdown visible corresponde a la última pista procesada o reutilizada con éxito. Escribir cada archivo completo en un temporal y sustituir el destino de forma atómica. Si falla el proveedor, conservar la transcripción y cualquier resumen previo válido. Git ignora `output/`.

## Organización del código

El paquete vive en `src/algrano/` y el comando se declara en `pyproject.toml`. El subcomando `ui` lanza la interfaz web de `src/algrano/web/`, que reutiliza el mismo pipeline. Durante la implementación, separar la descarga y normalización de subtítulos de la llamada al modelo y la generación de Markdown. Las llamadas al modelo se concentran en `src/algrano/harnesses/`: un módulo por CLI y una base común para la ejecución. `src/algrano/labels.py` reúne la taxonomía, el perfil de cada canal, el prompt y la validación de la clasificación; usa esos mismos harnesses. `src/algrano/relabel.py` recorre la biblioteca, un canal o un vídeo para reclasificarlos, y lo comparten `algrano reclasificar` y la web. Usar `argparse`, `subprocess`, `json` y `pathlib` de la biblioteca estándar. Gestionar `yt-dlp` con uv al introducir la descarga. Cada CLI de agente (Codex, Claude Code y Antigravity) se instala y autentica por separado. Su uso con una cuenta depende del plan y sus límites.

## Secuencia de implementación

1. Validar URL y descargar una pista. Probar un vídeo con subtítulos manuales, otro con automáticos y uno sin pistas compatibles.
2. Normalizar los segmentos y guardar el original. Comprobar con una muestra local los tiempos, los subtítulos que se solapan y el segundo exacto de cada enlace.
3. Integrar Codex con respuesta estructurada y generar el Markdown. Probar con una respuesta simulada válida, otra con referencias inválidas y un fallo del proveedor.
4. Cubrir transcripciones largas y comprobar el flujo de principio a fin con un tutorial, una entrevista larga y una charla con subtítulos automáticos. Revisar a mano si el resumen ahorra tiempo y si sus enlaces llevan a los fragmentos que respaldan los puntos.

## Fase 2. Procesar un canal de YouTube

### Interfaz y catálogo

```sh
uv run algrano 'https://www.youtube.com/@canal'
uv run algrano 'https://www.youtube.com/@canal' --limit 10
```

Aceptar URLs de canal con `@nombre` o `/channel/<id>`. Resolver ambas formas al ID estable del canal y enumerar con `yt-dlp` sus vídeos públicos, Shorts y directos archivados disponibles. Omitir emisiones en curso y estrenos pendientes. Deduplicar por ID de vídeo antes de procesar. Sin límite, recorrer todo el catálogo. Con `--limit N`, seleccionar hasta los N vídeos más recientes por fecha de publicación antes de consultar la caché. Si la fecha de alguna entrada es desconocida, ordenarla al final y conservar el orden de enumeración entre entradas sin fecha.

### Ejecución y reanudación

Procesar en serie y reutilizar el flujo individual con la misma preferencia de idioma. Usar la carpeta del canal y los slugs ya asignados para que una ejecución por canal y una individual compartan los resultados. Al repetir el comando, volver a enumerar el catálogo y procesar los nuevos o pendientes. Si el resumen de la pista ya existe, reutilizarlo. Si solo existe la transcripción, continuar con la generación del resumen.

Registrar el resultado de cada vídeo en `output/<slug-del-canal>/.algrano/catalog.json`, con estados de pendiente, resumido, sin subtítulos o fallido y el motivo cuando corresponda. Actualizarlo de forma atómica después de cada vídeo. Si un vídeo carece de subtítulos o tiene un error propio, continuar con el siguiente y volver a comprobarlo en una ejecución posterior. Si el harness alcanza un límite de uso o deja de estar disponible, interrumpir el lote con un diagnóstico y dejar los vídeos restantes pendientes. Si se interrumpe el proceso entre el guardado de un resumen y la actualización del catálogo, reutilizar el archivo guardado al reanudar.

### Índice y validación

Generar `output/<slug-del-canal>/_indice.md` a partir del catálogo local. Incluir título, fecha de publicación cuando esté disponible, idea central y enlace relativo al Markdown de cada vídeo completado. Mostrar también los vídeos pendientes, sin subtítulos o fallidos con su estado. Regenerar el índice al terminar el recorrido o al detenerse por un fallo del proveedor.

Empezar con `--limit 10` en un canal real y medir el tiempo y cuántos vídeos tienen subtítulos aprovechables. Verificar que repetir la ejecución reutiliza los resúmenes, que una interrupción permite continuar y que un vídeo sin subtítulos o con error no impide procesar el siguiente. Abrir varios enlaces del índice y de los resúmenes antes de lanzar el histórico completo.

## Interfaz web

`uv run algrano ui` levanta una aplicación local en `src/algrano/web/`, construida con FastAPI, Jinja2 y htmx. Sin Node: htmx, su extensión SSE y el CSS viven en `static/`, así que no hay CDN y funciona sin conexión.

El sistema visual sigue `DESIGN.md` y las reglas de marca de `BRAND.md`. Los tokens (colores, tipografía, espaciado y componentes) están en `static/app.css`; las fuentes autoalojadas (OFL, con `OFL.txt`) en `static/fonts/`; los iconos Lucide en el sprite `static/icons.svg`, usado por la macro `partials/icons.html`; y los logotipos e isotipos en `static/brand/`.

Módulos:

- `app.py`: `create_app(output, config_path)` monta las rutas, las plantillas, los estáticos y el middleware de seguridad. `serve()` arranca uvicorn en `127.0.0.1`.
- `routes_library.py`, `routes_jobs.py` y `routes_settings.py`: rutas de cada área. Los fragmentos para htmx están en `templates/partials/`.
- `library.py`: consultas de solo lectura sobre `output/` (canales, vídeos, búsqueda y detalle de un vídeo con su resumen y transcripción).
- `jobs.py`: `JobManager`, que gestiona la cola de trabajos (resúmenes y reclasificaciones).
- `config_io.py`: lectura y escritura de `algrano.toml`.

Decisiones principales:

- **Un único trabajador**: un hilo consume una cola FIFO. Los harnesses y la escritura del catálogo no admiten concurrencia. Cada trabajo llama a `process_video` o `process_channel` con los mismos parámetros que la CLI, y la resolución de ajustes (`cli.resolve_settings`) es la misma.
- **Log en vivo**: el `log` del pipeline escribe en el buffer del trabajo. `GET /trabajos/{id}/stream` emite un evento SSE `log` por línea, escapada, y un evento `done` con el estado final.
- **Cancelación**: el trabajo marca una bandera y el siguiente `log` lanza `KeyboardInterrupt`. `process_channel` ya captura esa excepción, guarda el catálogo y el índice, y la relanza. La cancelación surte efecto entre etapas; la llamada al harness en curso no se interrumpe.
- **Categorías y etiquetas**: la biblioteca filtra por `?categoria=` y `?tag=`, con vistas en `/categoria/{slug}` y `/t/{tag}`, y la búsqueda también encuentra etiquetas. La edición de la clasificación es un formulario htmx, `POST /c/{canal}/{video}/etiquetas`, que guarda con `source = manual` y pasa por el mismo middleware CSRF. La página del canal muestra la categoría habitual y el aviso de cambio de temática. La reclasificación con IA es un trabajo de tipo `relabel` (`POST /trabajos/reclasificar` con `canal`, `video`, `only_pending` y `force`) que usa `relabel.relabel`, la misma función que `algrano reclasificar`, y respeta las ediciones manuales salvo con `force`.
- **Historial en memoria**: los resultados quedan en disco, pero la lista de trabajos se pierde al reiniciar.
- **Seguridad**: solo escucha en `127.0.0.1`. En los métodos que no son GET, HEAD u OPTIONS, el middleware exige que `Host` sea localhost y que `Origin`, si existe, también lo sea. Así se evitan las peticiones entre sitios (CSRF) y el DNS rebinding. Los datos externos (subtítulos, resúmenes) se muestran con autoescape de Jinja2.
- **Configuración**: `config_io.save_config` serializa el TOML con un escritor mínimo (sin comentarios) y lo valida con `load_settings` sobre un temporal. Solo si es válido, copia el original a `algrano.toml.bak` y lo reemplaza con `write_atomic`.
