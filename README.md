<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/lockup-dark.svg">
    <img src="assets/brand/lockup-light.svg" alt="algrano. — Síntesis multimodal · vídeo, audio, texto" width="520">
  </picture>
</p>

<p align="center">
  <strong>Convierte un vídeo de YouTube en un resumen en español, con enlaces a sus momentos clave.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12-10B981?style=flat-square&labelColor=09090B&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/uv-managed-10B981?style=flat-square&labelColor=09090B&logo=uv&logoColor=white" alt="uv">
  <img src="https://img.shields.io/badge/harness-codex%20%C2%B7%20claude%20%C2%B7%20antigravity-10B981?style=flat-square&labelColor=09090B" alt="Harness: Codex, Claude Code, Antigravity">
  <img src="https://img.shields.io/badge/interfaz-web%20local-10B981?style=flat-square&labelColor=09090B" alt="Interfaz web local">
</p>

<p align="center">
  <a href="#requisitos">Requisitos</a> ·
  <a href="#uso">Uso</a> ·
  <a href="#configuración">Configuración</a> ·
  <a href="#interfaz-web">Interfaz web</a> ·
  <a href="ARCHITECTURE.md">Arquitectura</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/screenshots/library-dark.png">
    <img src="assets/screenshots/library-light.png" alt="Biblioteca de la interfaz web de algrano" width="860">
  </picture>
</p>

Pega una URL de vídeo o de canal y AlGrano descarga los subtítulos y, con tu CLI de IA, genera una síntesis con la idea central, un resumen, los puntos clave y los ejemplos, todo enlazado a su momento del vídeo. Después clasifica el vídeo por categoría y etiquetas. Todo se guarda en Markdown en `output/` y se puede explorar desde la terminal o desde una interfaz web local. El diseño está en [ARCHITECTURE.md](ARCHITECTURE.md).

## Requisitos

- [uv](https://docs.astral.sh/uv/) (Python 3.12).
- Al menos el CLI del harness que vayas a usar, instalado y con sesión iniciada. Los resúmenes consumen el plan de tu cuenta:
  - [Codex CLI](https://developers.openai.com/codex) (`codex`, harness por defecto): `codex login`. Los datos se envían a OpenAI.
  - [Claude Code](https://claude.com/claude-code) (`claude`): ejecuta `claude` y después `/login`. Los datos se envían a Anthropic.
  - Antigravity (`agy`): sesión iniciada en el CLI. Los datos se envían a Google y, según el modelo elegido, al proveedor de ese modelo. `agy models` lista los modelos disponibles.

Cursor no está soportado.

## Uso

```sh
uv sync --locked
uv run algrano 'https://www.youtube.com/watch?v=VIDEO_ID'
uv run algrano 'https://youtu.be/VIDEO_ID' --lang en --refresh-summary
```

El comando imprime la ruta del resumen, por ejemplo `output/mi-canal/video-guay-de-ia.md`. El progreso y los errores van a la salida de error.

| Opción | Efecto |
|---|---|
| `--lang CODIGO` | Idioma de la pista de subtítulos. Por defecto busca español y luego inglés, prefiriendo pistas manuales. |
| `--refresh-summary` | Regenera el resumen con la transcripción guardada. Sirve también para añadir el resumen desarrollado a resúmenes antiguos que no lo tienen. |
| `--output DIR` | Carpeta de salida (por defecto `output/`). |
| `--harness {codex,claude,antigravity}` | CLI que genera el resumen en esta ejecución. Por defecto, `codex`. |
| `--model MODELO` (alias `--codex-model`) | Modelo del harness activo. Por defecto, el de cada CLI. |
| `--reasoning-effort NIVEL` (alias `--reasoning`) | Esfuerzo de razonamiento del harness activo. Los valores válidos dependen del harness (ver [Configuración](#configuración)). |
| `--timeout SEGUNDOS` | Tiempo límite por llamada al harness. Sobrescribe la configuración (por defecto 600). |
| `--config RUTA` | Archivo TOML de configuración (por defecto `algrano.toml`). |
| `--refresh-labels` | Vuelve a clasificar el vídeo (categoría y etiquetas) sin regenerar el resumen. |
| `--no-labels` | No clasifica el vídeo en esta ejecución. |

Las transcripciones y resúmenes se guardan en `output/<canal>/.algrano/` y se reutilizan en ejecuciones posteriores.

### Configuración

Los valores por defecto están en `algrano.toml`, en la carpeta desde la que se ejecuta el comando:

```toml
harness = "codex"   # codex | claude | antigravity
timeout = 600

[codex]
# model = "gpt-5.5"
# reasoning_effort = "medium"   # low | medium | high | xhigh | max
# timeout = 600                 # sobrescribe el timeout global para este harness
# bin = "codex"                 # ruta o nombre del ejecutable

[claude]
# model = "sonnet"
# reasoning_effort = "medium"   # low | medium | high | xhigh | max
# bin = "claude"

[antigravity]
# model = "claude-sonnet-5-5-medium"   # `agy models` lista los modelos
# reasoning_effort = "medium"          # low | medium | high | xhigh | max
# bin = "agy"

[labels]
# enabled = true
# max_tags = 8
# categories = ["Tecnología", "Ciencia"]   # semilla opcional
# [labels.aliases]
# ai = "ia"
```

Los tres harness admiten los niveles de `reasoning_effort` `low`, `medium`, `high`, `xhigh` y `max`. Antigravity no acepta el esfuerzo con todos los modelos; en ese caso, el nivel puede ir en el nombre del modelo.

Para ajustes locales, copia `.env.example` a `.env` y descomenta las variables que quieras cambiar. También se pueden definir como variables de entorno:

- `ALGRANO_HARNESS` y `ALGRANO_TIMEOUT`.
- `ALGRANO_LABELS_ENABLED` activa o desactiva la clasificación por categorías y etiquetas (`true` o `false`).
- Por harness, `ALGRANO_CODEX_MODEL`, `ALGRANO_CODEX_REASONING_EFFORT`, `ALGRANO_CODEX_TIMEOUT`, `ALGRANO_CODEX_BIN` y las equivalentes con `CLAUDE` y `ANTIGRAVITY`.

`ALGRANO_MODEL` y `ALGRANO_REASONING_EFFORT` siguen funcionando como alias obsoletos de las de Codex, pero muestran un aviso. Las claves desconocidas o los valores no válidos en el TOML provocan un error. El comando indica en la salida de error el harness, el modelo y el razonamiento efectivos.

Por orden de prioridad, de mayor a menor:

1. Flags del comando (`--harness`, `--model`, `--reasoning-effort`, `--timeout`). `--model` y `--reasoning-effort` se aplican solo al harness activo.
2. Variables de entorno reales.
3. `.env` en la carpeta actual.
4. `algrano.toml` en la carpeta actual, o el indicado con `--config RUTA`.
5. Valores por defecto: harness `codex`, timeout de 600 segundos y, para modelo y razonamiento, los de cada CLI.

Para probar un cambio puntual sin tocar la configuración:

```sh
uv run algrano 'https://www.youtube.com/watch?v=VIDEO_ID' --harness claude --reasoning-effort high --refresh-summary
```

Un resumen ya guardado no se regenera al cambiar de harness o de modelo. Para generarlo de nuevo, usa `--refresh-summary`.

### Canales completos

```sh
uv run algrano 'https://www.youtube.com/@canal' --limit 10
uv run algrano 'https://www.youtube.com/channel/UC...'
```

Recorre vídeos, Shorts y directos archivados en serie y genera `output/<canal>/_indice.md` con enlaces a cada resumen. `--limit N` procesa los N vídeos más recientes; sin límite, todo el canal. El estado de cada vídeo queda en `output/<canal>/.algrano/catalog.json`, así que al repetir el comando solo se procesan los nuevos o pendientes, y una interrupción (Ctrl-C) se puede reanudar. Un vídeo sin subtítulos o con error no detiene el lote. Si el harness alcanza su límite de uso o no hay sesión iniciada, el lote se detiene y los vídeos restantes quedan pendientes.

Las fechas del listado del canal son aproximadas hasta que se procesa cada vídeo, y los Shorts no traen fecha, por lo que con `--limit` se ordenan después de los vídeos con fecha.

### Categorías y etiquetas

Tras generar el resumen, AlGrano asigna al vídeo una categoría y entre 3 y 8 etiquetas. Lo hace con una llamada aparte al mismo harness, sobre el resumen y no sobre la transcripción, así que los datos se envían al mismo proveedor que el resumen.

- La taxonomía crece sola, pero con criterio: el modelo intenta encajar el vídeo en una categoría existente y solo crea una nueva si ninguna sirve. Python además reasigna a la existente los casi duplicados. Puedes fijar categorías semilla en `[labels].categories`.
- Cada canal tiene una categoría habitual, calculada con sus últimos 10 vídeos clasificados o fijada en `canal.json` (clave `category`). Sirve de pista, pero cada vídeo se analiza igual: si no encaja, queda como excepción. Si 3 de los últimos 5 vídeos son excepciones con la misma categoría, AlGrano avisa de un posible cambio de temática.
- Las etiquetas se normalizan, reutilizan el vocabulario de la biblioteca y admiten alias definidos en `[labels.aliases]`.
- Una clasificación editada a mano desde la interfaz web no se sobrescribe, salvo con `--force`.

Para desactivarlo, usa `[labels] enabled = false` o `ALGRANO_LABELS_ENABLED=false`.

```sh
uv run algrano etiquetas
uv run algrano etiquetas --canal mi-canal
uv run algrano reclasificar --solo-pendientes
uv run algrano reclasificar --canal mi-canal --force
```

- `etiquetas` lista las categorías y etiquetas de la biblioteca con sus recuentos.
- `reclasificar` clasifica o vuelve a clasificar la biblioteca en orden cronológico, sin regenerar resúmenes. `--solo-pendientes` procesa solo los vídeos sin clasificar, y `--force` sobrescribe también las ediciones manuales.

### Interfaz web

```sh
uv run algrano ui
uv run algrano ui --output DIR --config RUTA --port 8765 --no-browser
```

Arranca la aplicación web `algrano.` en `http://127.0.0.1:8765` y la abre en el navegador (salvo con `--no-browser`). Sirve para explorar `output/` y lanzar trabajos sin usar la terminal. La cabecera tiene tres secciones: **Biblioteca**, **Trabajos** y **Ajustes**.

- **Biblioteca** (inicio):
  - «Condensa un vídeo o un canal»: pega la URL y pulsa «Resumir». Mientras escribes, detecta si es un vídeo o un canal y avisa si ya está en la biblioteca. En «Opciones avanzadas» eliges el idioma de los subtítulos, el límite de vídeos recientes (solo canales), «Regenerar el resumen con la transcripción guardada», «Volver a clasificar (categoría y etiquetas)», y el motor, modelo, razonamiento y tiempo límite de esa ejecución.
  - «Últimos resúmenes»: los 8 más recientes, con miniatura, canal, fecha e idea central.
  - «Canales»: cada canal con sus contadores (resumidos, pendientes, sin subtítulos, fallidos) y la fecha de actualización.
  - «Buscar vídeos»: busca por título, categoría o etiqueta, y el panel «Filtrar por categoría o etiqueta» filtra por ambas. Los resultados se pueden ordenar por título o fecha.
- **Canal**: contadores del canal y enlace a YouTube. Muestra la temática habitual y, si lo detecta, el aviso de posible cambio de temática. «Etiquetar síntesis sin clasificar» y «Reclasificar todo» clasifican con IA los vídeos del canal. «Procesar pendientes», con un límite opcional, procesa los vídeos nuevos y reintenta los pendientes y fallidos. La tabla de vídeos se filtra por estado y se ordena por título o fecha.
- **Vídeo**: categoría y etiquetas como chips enlazados, duración, tiempo de lectura e idioma de la pista (con aviso si los subtítulos son automáticos). Tiene dos pestañas:
  - «Síntesis»: idea central, «Resumen», «Puntos clave» y «Ejemplos». Al pulsar una marca de tiempo se abre un mini-reproductor fijo abajo a la derecha que salta a ese momento; los clics siguientes solo cambian de punto.
  - «Transcripción»: los segmentos citados aparecen resaltados y llevan un enlace «Ver en la síntesis». Tiene buscador propio.

  En «Más acciones» puedes regenerar el resumen (eligiendo motor, modelo y razonamiento), editar la categoría y las etiquetas a mano, reclasificarlas con IA (pide confirmación si se editaron a mano) y, si hay varias, cambiar de pista de subtítulos.
- **Categoría** y **etiqueta**: al pulsar un chip se abre la lista de vídeos de esa categoría o etiqueta.
- **Trabajos**: lista de los trabajos de la sesión con tipo (vídeo, canal o etiquetas), objetivo, motor, hora y estado. La cabecera indica cuántos hay en curso. La página de cada trabajo muestra los parámetros, el progreso, el registro en vivo y un botón para cancelar. Al terminar, ofrece «Abrir síntesis» o «Abrir canal» con los contadores, o los clasificados, omitidos, manuales conservados y fallidos si es una reclasificación.
- **Ajustes**: editor de `algrano.toml`.
  - Motor por defecto y tiempo límite global.
  - Por cada motor: modelo, razonamiento, tiempo límite y ejecutable, con un aviso de si se encuentra el ejecutable.
  - Junto a cada campo aparecen el valor efectivo y su origen.
  - La tarjeta «Clasificación con IA» lanza «Etiquetar síntesis sin clasificar» o «Reclasificar todo» sobre toda la biblioteca.
  - La sección `[labels]` no se edita desde aquí.

<p align="center">
  <img src="assets/screenshots/video-dark.png" alt="Página de un resumen con categoría, etiquetas y marcas de tiempo" width="860">
</p>

El botón de tema de la cabecera alterna entre sistema, claro y oscuro. Por defecto sigue el del sistema, y la elección se guarda en el navegador. Las fuentes (Plus Jakarta Sans, Inter y JetBrains Mono) y los iconos se sirven desde el propio proyecto.

Notas:

- Solo escucha en `127.0.0.1`, y rechaza las peticiones que modifican datos si llegan desde otros sitios web.
- Los trabajos se ejecutan uno a uno, en orden de llegada. El historial vive en memoria y se pierde al reiniciar, pero los resultados quedan en `output/`.
- Cancelar detiene el trabajo entre etapas. La llamada al harness que esté en curso termina o agota su tiempo límite.
- Al guardar Ajustes se reescribe `algrano.toml` sin sus comentarios y se crea una copia `algrano.toml.bak`.
- Las variables de entorno y `.env` siguen teniendo prioridad sobre `algrano.toml`, también desde la interfaz.
- Sin conexión, la interfaz funciona salvo las miniaturas de los vídeos y el reproductor de YouTube, que la necesitan.

## Desarrollo

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```
