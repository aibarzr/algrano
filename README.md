# AlGrano

AlGrano convierte una URL de YouTube en un resumen en español con enlaces a los momentos clave del vídeo. El diseño está en [ARCHITECTURE.md](ARCHITECTURE.md).

## Requisitos

- [uv](https://docs.astral.sh/uv/) (Python 3.12).
- [Codex CLI](https://developers.openai.com/codex) instalado y con sesión iniciada (`codex login`). Los resúmenes consumen el plan de tu cuenta.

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
| `--refresh-summary` | Regenera el resumen con la transcripción guardada. |
| `--output DIR` | Carpeta de salida (por defecto `output/`). |
| `--model MODELO` (alias `--codex-model`) | Modelo que usa Codex. Por defecto, el de Codex salvo que se configure otro. |
| `--reasoning-effort NIVEL` (alias `--reasoning`) | Esfuerzo de razonamiento: `minimal`, `low`, `medium`, `high` o `xhigh`. |
| `--timeout SEGUNDOS` | Tiempo límite por llamada a Codex. Sobrescribe la configuración (por defecto 600). |
| `--config RUTA` | Archivo TOML de configuración (por defecto `algrano.toml`). |

Las transcripciones y resúmenes se guardan en `output/<canal>/.algrano/` y se reutilizan en ejecuciones posteriores.

### Configuración

Los valores por defecto están en `algrano.toml`, en la carpeta desde la que se ejecuta el comando:

```toml
[codex]
# model = "gpt-5.5"
# reasoning_effort = "medium"   # minimal | low | medium | high | xhigh
timeout = 600
```

Para ajustes locales, copia `.env.example` a `.env` y descomenta las variables que quieras cambiar (`ALGRANO_MODEL`, `ALGRANO_REASONING_EFFORT`, `ALGRANO_TIMEOUT`). También se pueden definir como variables de entorno. Las claves desconocidas o los valores no válidos en el TOML provocan un error. El comando indica en la salida de error el modelo y el razonamiento efectivos.

Por orden de prioridad, de mayor a menor:

1. Flags del comando (`--model`, `--reasoning-effort`, `--timeout`).
2. Variables de entorno reales.
3. `.env` en la carpeta actual.
4. `algrano.toml` en la carpeta actual, o el indicado con `--config RUTA`.
5. Valores por defecto: timeout de 600 segundos; modelo y razonamiento, los de Codex.

Para probar un cambio puntual sin tocar la configuración:

```sh
uv run algrano 'https://www.youtube.com/watch?v=VIDEO_ID' --reasoning-effort high --refresh-summary
```

Un resumen ya guardado no se regenera al cambiar el modelo o el razonamiento. Para generarlo de nuevo con otro modelo, usa `--refresh-summary`.

### Canales completos

```sh
uv run algrano 'https://www.youtube.com/@canal' --limit 10
uv run algrano 'https://www.youtube.com/channel/UC...'
```

Recorre vídeos, Shorts y directos archivados en serie y genera `output/<canal>/_indice.md` con enlaces a cada resumen. `--limit N` procesa los N vídeos más recientes; sin límite, todo el canal. El estado de cada vídeo queda en `output/<canal>/.algrano/catalog.json`, así que al repetir el comando solo se procesan los nuevos o pendientes, y una interrupción (Ctrl-C) se puede reanudar. Un vídeo sin subtítulos o con error no detiene el lote; si Codex alcanza su límite de uso, el lote se detiene y los vídeos restantes quedan pendientes.

Las fechas del listado del canal son aproximadas hasta que se procesa cada vídeo, y los Shorts no traen fecha, por lo que con `--limit` se ordenan después de los vídeos con fecha.

## Desarrollo

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```
