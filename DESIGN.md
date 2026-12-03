# Design System Specification — algrano.

> **Project:** `algrano` ([github.com/aibarzr/algrano](https://github.com/aibarzr/algrano))  
> **Domain:** Multimodal Content Synthesis (Video, Audio, Text)  
> **Version:** 1.0.0

---

## 1. Visual Theme & Atmosphere

**algrano.** embodies **Surgical Synthesis**—a utilitarian, zero-fluff interface engineered for rapid information extraction. Inspired by modern developer tooling (Linear, Raycast) and Google's Material design principles for high-contrast legibility, the aesthetic prioritizes high signal-to-noise ratios, crisp hairlines, and generous whitespace.

* **Mood:** Focused, fast, precise, and uncrowded.
* **Surface Philosophy:** Dark-mode first (`#0A0A0A` canvas) with tonal surface elevation rather than heavy drop shadows. Light mode (`#FAFAFA` canvas) uses subtle hairline borders (`1px`) to separate content planes without visual clutter.
* **Multimodal Agnosticism:** UI elements avoid legacy media metaphors (play buttons, film strips). Instead, visual cues rely on structured blocks, convergence indicators, and clean monospace source tags (`VIDEO`, `AUDIO`, `TEXT`).

---

## 2. Color Palette & Roles

All colors are defined with explicit semantic roles to guarantee WCAG AA/AAA contrast compliance across both themes.

### 2.1 Brand & Accent Tokens

| Role | Token Name | Hex | RGB | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Primary Accent** | `--color-accent-primary` | `#10B981` | `16, 185, 129` | Primary CTAs, active focus indicators, synthesis completion status, brand dot. |
| **Accent Hover** | `--color-accent-hover` | `#059669` | `5, 150, 105` | Hover and active press states on primary interactive elements. |
| **Accent Subtle** | `--color-accent-subtle` | `#10B9811F` | `16, 185, 129, 0.12` | Selected item backgrounds, active filter chips, positive status tint. |

### 2.2 Neutral & Surface Tokens

| Role | Token Name | Dark Mode (Default) | Light Mode | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Canvas Background** | `--bg-canvas` | `#0A0A0A` | `#FAFAFA` | Root viewport background. |
| **Base Surface** | `--bg-surface` | `#141416` | `#FFFFFF` | Primary synthesis cards, input containers, drawers. |
| **Elevated Surface** | `--bg-elevated` | `#1E1E22` | `#F4F4F5` | Hover states on list rows, dropdown menus, tooltips. |
| **Hairline Border** | `--border-default` | `#26262A` | `#E4E4E7` | `1px` structural dividers, card outlines, inactive inputs. |
| **Strong Border** | `--border-strong` | `#3F3F46` | `#D4D4D8` | Focused inputs, active card outlines. |
| **Primary Ink** | `--text-primary` | `#FFFFFF` | `#09090B` | Headings, primary synthesis bullet points, wordmark. |
| **Secondary Ink** | `--text-secondary` | `#A1A1AA` | `#52525B` | Supporting summaries, descriptions, inactive tabs. |
| **Muted Ink** | `--text-muted` | `#71717A` | `#A1A1AA` | Placeholders, disabled labels, subtle metadata. |

### 2.3 Semantic Source Tokens (Multimodal)
Used strictly for compact source badges (`11px` monospace) to distinguish input origins:

| Source Type | Text / Icon Hex | Subtle Fill (Dark) | Subtle Fill (Light) |
| :--- | :--- | :--- | :--- |
| **Video (`VIDEO`)** | `#3B82F6` | `rgba(59, 130, 246, 0.14)` | `rgba(59, 130, 246, 0.10)` |
| **Audio (`AUDIO`)** | `#8B5CF6` | `rgba(139, 92, 246, 0.14)` | `rgba(139, 92, 246, 0.10)` |
| **Text (`TEXT`)** | `#F59E0B` | `rgba(245, 158, 11, 0.14)` | `rgba(245, 158, 11, 0.10)` |

---

## 3. Typography Rules

The type system pairs a tight geometric sans-serif for display and brand elements with an ultra-legible neo-grotesque for dense reading and a monospace face for structured metadata.

### 3.1 Font Stack
* **Display & Wordmark:** `'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif`
* **Body & UI Controls:** `'Inter', 'Geist Sans', system-ui, sans-serif`
* **Monospace & Metadata:** `'JetBrains Mono', 'Geist Mono', monospace`

### 3.2 Type Scale

| Level | Font Family | Size | Weight | Line Height | Letter Spacing | Case / Style |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Wordmark (`algrano.`)** | Plus Jakarta Sans | `24px` (`1.5rem`) | `800` | `1.0` | `-0.03em` | Lowercase |
| **Page Title (`H1`)** | Plus Jakarta Sans | `28px` (`1.75rem`) | `700` | `1.2` | `-0.02em` | Sentence case |
| **Section Heading (`H2`)** | Inter | `18px` (`1.125rem`) | `600` | `1.35` | `-0.01em` | Sentence case |
| **Card Title (`H3`)** | Inter | `15px` (`0.9375rem`) | `600` | `1.4` | `0em` | Sentence case |
| **Synthesis Body** | Inter | `16px` (`1rem`) | `400` | `1.65` | `0em` | Sentence case, max-width `68ch`. Reading-view size: applies to running text in the video summary card (overview, takeaways); the rest of the UI stays at 15px |
| **UI Label / Button** | Inter | `13px` (`0.8125rem`) | `500` | `1.0` | `0em` | Sentence case |
| **Eyebrow / Tagline** | JetBrains Mono | `11px` (`0.6875rem`) | `500` | `1.4` | `0.10em` | Uppercase |
| **Timestamp / Source Badge** | JetBrains Mono | `11px` (`0.6875rem`) | `500` | `1.0` | `0.04em` | Uppercase / Tabular figures |

---

## 4. Layout & Spacing Principles

### 4.1 Spatial Grid & Rhythm
* **Base Unit:** `4px` (`0.25rem`). All margins, paddings, and gaps must be multiples of `4px` (`4, 8, 12, 16, 20, 24, 32, 48, 64`).
* **Container Widths:**
  * **Page (`.wrap`):** Max-width `1080px`, centered. Every page and the top bar share this single container, so content never shifts horizontally when navigating.
  * **Use the width, keep the measure:** content fills the page container; long text never runs edge to edge. When text would leave space unused, the leftover width goes to a side column, never to a narrower page:
    * **Synthesis Reading View:** text column (~76ch) plus a sticky section index on the right (`.read-card`); the transcript tab puts search and filter in a sticky right column (`.transcript-layout`). Both switch on container width (`@container`, ≥760px), so they also collapse when the mini player takes the right side; below that they stack in a single column.
    * **Forms (Settings, New job):** full container width; fields sit in a 2-column grid.
    * **Running text outside the reading view:** `68ch` (`.prose`, `.lead`, `.takeaways`).
    * **Library hero:** the command bar stays centered at `720px` (`.measure-input`) as the landing focal point.
* **Density:** Medium-high in toolbars and metadata headers (`8px–12px` gaps); generous in reading zones (`24px–32px` vertical rhythm between synthesized takeaways).

---

## 5. Component Stylings

### 5.1 Primary Action Button (`Synthesize`)
* **Background:** `#10B981` (`--color-accent-primary`)
* **Text Color:** `#052E16` (Dark forest ink for maximum contrast on emerald)
* **Typography:** `Inter`, `13px`, Weight `600`
* **Padding:** `10px 16px`
* **Border Radius:** `6px`
* **Border:** `none`
* **States:**
  * *Hover:* Background shifts to `#059669` with `150ms ease` transition.
  * *Focus:* `2px` outer ring in `#10B981` with `2px` offset.
  * *Disabled:* Opacity `0.45`, cursor `not-allowed`.

### 5.2 Secondary / Ghost Button
* **Background:** `transparent`
* **Text Color:** `--text-secondary` (`#A1A1AA` dark / `#52525B` light)
* **Padding:** `8px 12px`
* **Border Radius:** `6px`
* **Border:** `1px solid var(--border-default)`
* **States:**
  * *Hover:* Background `--bg-elevated`, text shifts to `--text-primary`, border shifts to `--border-strong`.

### 5.3 Multimodal Input Bar (URL, Audio Dropzone, Text Paste)
* **Background:** `--bg-surface`
* **Border:** `1px solid var(--border-default)`
* **Border Radius:** `10px`
* **Padding:** `12px 16px`
* **Shadow:** None in dark mode; `0 1px 2px rgba(0, 0, 0, 0.04)` in light mode.
* **States:**
  * *Focus-within:* Border becomes `1px solid #10B981`, accompanied by a subtle `3px` glow (`rgba(16, 185, 129, 0.15)`).

### 5.4 Synthesis Result Card
* **Background:** `--bg-surface`
* **Border:** `1px solid var(--border-default)`
* **Border Radius:** `10px`
* **Padding:** `20px 24px`
* **Internal Structure:**
  1. **Header Row:** Flex row (`justify-content: space-between`), containing the Source Badge (`[VIDEO]`, `[AUDIO]`, or `[TEXT]`) + compression metric (e.g., `18m → 45s read`) in `JetBrains Mono`.
  2. **Takeaway List:** Unordered list with `12px` vertical gap between items. Bullet markers use `6px` circular dots in `#10B981`.
  3. **Timestamp / Reference Chips:** Inline clickable pills (`background: var(--bg-elevated)`, `border-radius: 4px`, `padding: 2px 6px`, `font-family: JetBrains Mono`, `font-size: 11px`).

### 5.5 Iconography
* **Library:** `Lucide Icons`
* **Stroke Width:** `1.75px`
* **Default Size:** `16px` inside buttons/badges, `20px` in navigation/headers.