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
| `--codex-model MODELO` | Modelo que usa Codex. |
| `--timeout SEGUNDOS` | Tiempo límite por llamada a Codex (por defecto 600). |

Las transcripciones y resúmenes se guardan en `output/<canal>/.algrano/` y se reutilizan en ejecuciones posteriores.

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
