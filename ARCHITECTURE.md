# Arquitectura de AlGrano

## Objetivo

Convertir la URL de un vídeo en un resumen breve que permita decidir qué fragmentos merece la pena ver. Cada punto importante debe poder comprobarse en un momento concreto del vídeo.

El MVP es una CLI local para vídeos individuales de YouTube con subtítulos accesibles. Aceptará subtítulos manuales y automáticos, conservará la transcripción y redactará el resumen en español. La primera integración de IA será Codex CLI con una cuenta autenticada. La transcripción de audio con Whisper, otras plataformas, los lotes y la interfaz gráfica quedan para después de validar el flujo.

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

Usar `yt-dlp` para consultar metadatos y pistas sin descargar el vídeo, y después pedir solo los subtítulos de la pista elegida. Para YouTube, empezar por el formato JSON3 y verificar su disponibilidad al consultar las pistas. Guardar el original e identificar si es manual o automático. Cuando falten subtítulos, indicar el motivo y terminar.

### 2. Normalizar la transcripción

Transformar el JSON3 de YouTube en segmentos ordenados con un ID estable dentro de la pista, un inicio en milisegundos y el texto. Eliminar segmentos vacíos y reconocer las líneas que los subtítulos automáticos vuelven a mostrar al actualizar la ventana de texto. Conservar repeticiones que formen parte del discurso. Guardar el idioma, origen de la pista, título, ID del vídeo y URL canónica junto a los segmentos.

### 3. Generar y validar el resumen

Invocar `codex exec` como subproceso, con el prompt por entrada estándar y un esquema JSON para la respuesta. El prompt incluye segmentos numerados, pide una idea central, hasta cinco puntos clave y ejemplos concretos cuando estén presentes. Pide IDs de segmento para respaldar los puntos y ejemplos y que el modelo atribuya al vídeo sus afirmaciones.

Ejecutar Codex con sandbox de solo lectura y en un directorio temporal fuera del repositorio. Delimitar la transcripción como contenido del vídeo y tratar cualquier instrucción incluida en ella como datos. Pasar argumentos al subproceso sin intérprete de comandos, fijar un tiempo límite y usar la sesión autenticada existente. Los segmentos enviados se procesan con OpenAI. [Modo no interactivo de Codex](https://developers.openai.com/codex/noninteractive) · [Autenticación](https://developers.openai.com/codex/auth)

Para vídeos que excedan el presupuesto de entrada, dividir por límites de segmento, extraer puntos con sus IDs por bloque y sintetizar esos resultados en una segunda pasada. Conservar los IDs originales para que los enlaces sigan apuntando al vídeo completo.

Validar el resultado y rechazar las referencias a segmentos inexistentes. Generar los enlaces en Python usando la URL canónica y los segundos de inicio del segmento. Comprobar la correspondencia entre afirmación y fragmento durante las pruebas de calidad.

### 4. Guardar el resultado

```text
output/<video_id>/<idioma>-<origen>/
  subtitles.json3
  transcript.json
  summary.md
```

Crear el Markdown con título, enlace al vídeo, idioma y origen de la pista, idea central, puntos clave y ejemplos disponibles. Señalar cuándo la pista es automática. Reutilizar la transcripción guardada y el resumen existente de la misma pista en ejecuciones posteriores. Escribir cada archivo completo en un temporal y sustituir el destino de forma atómica. Si falla el proveedor, conservar la transcripción y cualquier resumen previo válido. Git ignora `output/`.

## Organización del código

El paquete vive en `src/algrano/` y el comando se declara en `pyproject.toml`. Durante la implementación, separar la descarga y normalización de subtítulos de la llamada al modelo y la generación de Markdown. Usar `argparse`, `subprocess`, `json` y `pathlib` de la biblioteca estándar. Gestionar `yt-dlp` con uv al introducir la descarga. Codex CLI se instala y autentica por separado. Su uso mediante una cuenta ChatGPT depende del plan y sus límites.

## Secuencia de implementación

1. Validar URL y descargar una pista. Probar un vídeo con subtítulos manuales, otro con automáticos y uno sin pistas compatibles.
2. Normalizar los segmentos y guardar el original. Comprobar con una muestra local los tiempos, los subtítulos que se solapan y el segundo exacto de cada enlace.
3. Integrar Codex con respuesta estructurada y generar el Markdown. Probar con una respuesta simulada válida, otra con referencias inválidas y un fallo del proveedor.
4. Cubrir transcripciones largas y comprobar el flujo de principio a fin con un tutorial, una entrevista larga y una charla con subtítulos automáticos. Revisar a mano si el resumen ahorra tiempo y si sus enlaces llevan a los fragmentos que respaldan los puntos.
