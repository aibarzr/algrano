# AlGrano

AlGrano es un proyecto personal para convertir una URL de YouTube en un resumen con enlaces a los momentos clave del vídeo.

El repositorio contiene el esqueleto del paquete y el [diseño del MVP](ARCHITECTURE.md). La descarga de subtítulos y la generación de resúmenes están pendientes de implementación.

## Desarrollo local

Necesitas [uv](https://docs.astral.sh/uv/). El proyecto usa Python 3.12 en desarrollo.

```sh
uv sync --locked
uv run --locked algrano
```

El comando actual muestra un mensaje de arranque. Cuando se implemente el MVP, aceptará una URL y guardará el resumen en Markdown junto a la transcripción local.
