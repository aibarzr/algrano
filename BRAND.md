# Guía de Identidad de Marca — algrano.

> **Proyecto:** `algrano` ([github.com/aibarzr/algrano](https://github.com/aibarzr/algrano))  
> **Propósito:** Normativa de uso, construcción y aplicación del logotipo e isotipo. Para tokens de interfaz y componentes UI, consulta [`DESIGN.md`](./DESIGN.md).

---

## 1. Concepto de Marca

**algrano.** representa la síntesis multimodal: condensar flujos extensos de información (**vídeo**, **audio** y **texto**) en su núcleo útil y accionable, eliminando el ruido y el relleno.

* **Nombre oficial:** `algrano.` (escrito siempre en minúsculas, incluyendo el punto final en aplicaciones de marca).
* **Tagline oficial:** `SÍNTESIS MULTIMODAL · VIDEO • AUDIO • TEXTO`

---

## 2. Anatomía del Logotipo

El logotipo se compone de dos elementos indisociables en su versión principal:

1. **Wordmark (`algrano`):** Tipografía geométrica *Plus Jakarta Sans ExtraBold* (`800`), en caja baja y con interletrado compacto (`-0.03em`) que refuerza visualmente la idea de compresión de datos.
2. **El Punto de Foco (Isotipo):** Sustituye al punto gramatical convencional. Consiste en un círculo en verde esmeralda (`#10B981`) con un grabado calado: **cinco haces** que entran desde la izquierda (a 0°, ±24° y ±48°) y convergen en un **núcleo circular de síntesis** situado a la derecha del centro. Los haces son cortes, no trazos: dejan ver el fondo, así que el isotipo funciona igual sobre fondo claro u oscuro.
   * **Proporción con el wordmark:** el diámetro del círculo mide 0,54 veces la altura de la x; queda separado de la «o» 0,06 veces la altura de la x y su centro está 0,2 veces la altura de la x por encima de la línea base, de modo que asoma ligeramente por debajo de ella.

---

## 3. Variantes y Archivos Oficiales

Los recursos vectoriales con fondo transparente (canal alfa) se almacenan en dos carpetas según su contexto de uso:

* `src/algrano/web/static/brand/`: versiones de la aplicación web. El wordmark es texto vivo con la fuente Plus Jakarta Sans incluida en el proyecto.
* `assets/brand/`: versiones para el README y GitHub. El wordmark está convertido a trazados, por lo que no depende de ninguna fuente instalada.

| Variante | Archivo | Uso recomendado |
| :--- | :--- | :--- |
| **Principal (Dark Mode)** | `logo-dark.svg` | Fondos oscuros (`#0A0A0A` a `#1E1E22`). Texto en blanco puro (`#FFFFFF`) + isotipo esmeralda (`#10B981`). |
| **Positivo (Light Mode)** | `logo-light.svg` | Fondos claros (`#FAFAFA` a `#FFFFFF`) y documentación impresa. Texto en carbón (`#09090B`) + isotipo esmeralda (`#10B981`). |
| **Isotipo aislado** | `icon.svg` | Favicons (`16×16px`, `32×32px`), avatar del repositorio en GitHub, iconos de aplicación y espacios cuadrados reducidos. |
| **Isotipo simplificado** | `icon-simple.svg` | Tamaños inferiores a `24px`: un solo punto sólido sin haces interiores (ver sección 4.2). |
| **Con Tagline (Lockup)** | `lockup-dark.svg` / `lockup-light.svg` | Cabeceras de presentación y pantallas de bienvenida. |
| **Vista previa social** | `social-preview.png` | Imagen de GitHub para redes sociales y Open Graph (`1280×640px`). |

---

## 4. Área de Protección y Tamaños Mínimos

### 4.1 Área de Seguridad (*Clearspace*)
Para garantizar la legibilidad e impacto visual, debe respetarse un margen libre alrededor de todo el logotipo donde no puede invadir ningún texto, borde ni elemento gráfico:

* **Unidad de medida ($X$):** El diámetro del círculo esmeralda del isotipo.
* **Margen mínimo:** $1X$ en los cuatro lados (superior, inferior, izquierdo y derecho).

### 4.2 Tamaños Mínimos de Reproducción
Por debajo de estas dimensiones los haces interiores del isotipo pierden definición:

* **Logotipo completo (`algrano.`):**
  * Digital: `88px` de ancho (altura aproximada de `20px`).
  * En barra de navegación (UI): `24px` de altura.
* **Isotipo aislado (`icon.svg`):**
  * Digital: `16px × 16px` (para tamaños inferiores a `24px`, utilizar la versión simplificada de un solo punto sólido sin haces interiores).

---

## 5. Paleta Oficial de Marca

| Muestra | Nombre | Hex | RGB | Rol |
| :--- | :--- | :--- | :--- | :--- |
| 🟢 | **Esmeralda Eléctrico** | `#10B981` | `16, 185, 129` | Color distintivo del isotipo y acento principal. |
| ⚫ | **Carbón Profundo** | `#09090B` | `9, 9, 11` | Tinta del logotipo en versión positiva y fondo oscuro. |
| ⚪ | **Blanco Puro** | `#FFFFFF` | `255, 255, 255` | Tinta del logotipo en versión negativa (modo oscuro). |

---

## 6. Usos Incorrectos (Qué evitar)

Para mantener la coherencia visual de **algrano.**, nunca realices las siguientes alteraciones:

* ❌ **No alterar colores:** No cambies el verde esmeralda del isotipo por otros tonos ni apliques degradados multicolor sobre el texto.
* ❌ **No deformar ni rotar:** Mantén siempre la proporción original (`aspect-ratio` bloqueado) y la alineación horizontal.
* ❌ **No añadir efectos:** Evita sombras paralelas (*drop shadows*), resplandores externos (*outer glow*) o contornos (*strokes*) alrededor de las letras.
* ❌ **No cambiar la tipografía:** Nunca reescribas `algrano.` usando fuentes con serifa, manuscritas o condensadas.
* ❌ **No usar el tagline en tamaños pequeños:** Si el logotipo mide menos de `160px` de ancho, omite el subtítulo `SÍNTESIS MULTIMODAL · VIDEO • AUDIO • TEXTO`.
* ❌ **No usar fondos de bajo contraste:** No coloques la versión oscura sobre fondos grises medios ni el isotipo esmeralda directamente sobre fondos verdes o azulados saturados.