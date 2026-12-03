# Capturas para la evaluación de UX/UI de algrano.

Capturas de la interfaz web local (`uv run algrano ui`), una por pantalla y estado. Cada imagen muestra la página entera, de arriba abajo, salvo las marcadas como «ventana» en la tabla, que muestran solo lo que se ve en pantalla porque el estado es un modal o un elemento flotante.

| Carpeta | Viewport | Tema |
|---|---|---|
| `escritorio-claro/` | 1440 px de ancho | claro |
| `escritorio-oscuro/` | 1440 px de ancho | oscuro |
| `movil-claro/` | 390 px de ancho | claro |

Los nombres de archivo coinciden en las tres carpetas. `41-video-etiquetas-desplegadas` solo está en móvil, porque en escritorio todas las etiquetas caben y no aparece el botón «+N».

## Contexto

algrano convierte vídeos y canales de YouTube en síntesis en español con enlaces a sus momentos clave. La interfaz tiene tres secciones en la cabecera: **Biblioteca**, **Trabajos** y **Ajustes**. El botón de la derecha cambia el tema (sistema, claro u oscuro).

Los datos de la biblioteca son reales: una copia de la biblioteca de trabajo. Los trabajos de la sección Trabajos son simulados para mostrar todos sus estados sin lanzar procesos reales. En el canal «Programador X» se han marcado dos vídeos como fallidos, y en «Syntax» se ha quitado la clasificación a un vídeo, para mostrar esos estados.

## Pantallas y estados

| N.º | Pantalla | Estado |
|---|---|---|
| 01 | Biblioteca (inicio) | Por defecto |
| 02 | Biblioteca | «Opciones avanzadas» abiertas |
| 03 | Biblioteca | URL de un vídeo nuevo, detectado como vídeo |
| 04 | Biblioteca | URL de un vídeo que ya está en la biblioteca |
| 05 | Biblioteca | URL de un canal que ya está en la biblioteca |
| 06 | Biblioteca | URL de un canal nuevo |
| 07 | Biblioteca | URL que no es de YouTube |
| 08 | Biblioteca | Error al enviar (límite no válido) |
| 09 | Biblioteca | Búsqueda con resultados («claude») |
| 10 | Biblioteca | Búsqueda sin resultados |
| 11 | Biblioteca | Panel «Filtrar por categoría o etiqueta» abierto |
| 12 | Biblioteca | Filtro por categoría |
| 13 | Biblioteca | Filtro por categoría y etiqueta, ordenado por fecha |
| 14 | Biblioteca | Resultados filtrados, página 2 |
| 20 | Categoría | Lista de vídeos de una categoría |
| 21 | Etiqueta | Lista de vídeos de una etiqueta |
| 22 | Categoría | Categoría inexistente (404) |
| 30 | Canal | Con temática habitual |
| 31 | Canal | Filtro «pendientes» |
| 32 | Canal | Filtro «sin subtítulos» |
| 33 | Canal | Con vídeos fallidos |
| 34 | Canal | Filtro «fallidos» |
| 35 | Canal | Aviso de posible cambio de temática |
| 36 | Canal | Opciones de «Procesar pendientes» abiertas |
| 37 | Canal | Canal con un solo vídeo |
| 38 | Canal | Canal inexistente (404) |
| 40 | Vídeo | Pestaña «Síntesis» (subtítulos automáticos) |
| 41 | Vídeo | Todas las etiquetas desplegadas (solo móvil) |
| 42 | Vídeo | Pestaña «Transcripción» |
| 43 | Vídeo | Búsqueda en la transcripción |
| 44 | Vídeo | Menú «Más acciones» abierto |
| 45 | Vídeo | Diálogo «Regenerar resumen» (ventana) |
| 46 | Vídeo | Edición manual de categoría y etiquetas |
| 47 | Vídeo | Guardar la edición con la categoría vacía (ver notas) |
| 48 | Vídeo | Mini-reproductor abierto tras pulsar una marca de tiempo (ventana) |
| 49 | Vídeo | Resumen antiguo, sin la sección «Resumen» |
| 50 | Vídeo | Síntesis sin ejemplos |
| 51 | Vídeo | Sin clasificar |
| 52 | Vídeo | Vídeo inexistente (404) |
| 60 | Trabajos | Lista con todos los estados |
| 61 | Trabajo | Canal en curso, con progreso y registro |
| 62 | Trabajo | En cola |
| 63 | Trabajo | Vídeo completado |
| 64 | Trabajo | Canal completado con contadores |
| 65 | Trabajo | Vídeo fallido |
| 66 | Trabajo | Detenido por el proveedor (límite de uso) |
| 67 | Trabajo | Cancelado |
| 68 | Trabajo | Reclasificación completada |
| 69 | Trabajo | Trabajo inexistente |
| 70 | Ajustes | Por defecto |
| 71 | Ajustes | Tras guardar |
| 72 | Ajustes | Error de validación |
| 73 | Ajustes | Confirmación de «Reclasificar todo» (ventana) |
| 80 | Error | Página no encontrada (404) |

## Notas

- **47**: el servidor rechaza la categoría vacía con un mensaje de error, pero la interfaz no lo muestra. El formulario se queda abierto sin ningún aviso. La captura refleja lo que ve el usuario.
- **48**: el mini-reproductor muestra el reproductor real de YouTube.
- Las miniaturas de los vídeos se cargan desde YouTube.
