# UI/UX improvements: checklist

Findings from a review of the local web UI (`algrano ui`) on 2026-12-02, run against the real library in `output/`.

The review combines three things:

- reading the templates, `app.css` and the JS;
- screenshots of every page in dark and light themes, at 1440px and 390px wide;
- the taste-skill browser checker (`consistency.mjs`), run at 1440, 390 and 320px wide.

Motion items follow Emil Kowalski's design-engineering guidance.

**Status (2026-12-02): all items done**, merged through PRs #9–#18. Verified by rerunning the taste-skill checker on the merged home and video pages, at 1440, 390 and 320px wide. Every check tied to a checklist item passes: `text-contrast`, `tap-size`, `off-viewport`, `off-grid`, `button-styles`, `focus-visible`, `field-label`, `skip-link`, `form-fields`, `orphan`, `body-size`, `progress-bar` and `nav-family`.

Interactive fixes were also checked in a real browser, against a disposable copy of one channel and a copy of the config:
- Tabs: ArrowRight/Home and `#transcripcion` work.
- Transcript: search (9 matches, Escape restores all) and "Ver en la síntesis" (switches tab, highlights and scrolls to the cited point) work.
- Mini player: 200ms enter and 150ms exit, removed after the exit.
- Dialogs: scale from .96 over 200ms, 150ms exit.
- Pending states: plain forms disable the button and show the spinner; the htmx command bar disables during the request and shows the error inline.
- Touch targets: under iPhone 12 touch emulation every target measured 44px or more (timestamp chips 47, label chips 44–46, Opciones avanzadas 50, tabs, menu and theme toggle 45, inputs 44).
- Library-wide AI classification now lives in Ajustes and is no longer on the home page.

Two warnings remain on purpose:
- `cut-text` on the home page is the intended 2-line clamp of recent-summary descriptions.
- `off-grid` on the video page is the "Resumen" heading inside the summary card's padding.

The source tag after each item says where it came from:

- **seen**: visible in the screenshots
- **measured**: reported by the checker
- **code**: found by reading the source

Some checker rules were ignored on purpose because they are meant for marketing sites: hero fill, one section per screen, photos, effects, entrance animations, CTAs and share tags. One checker result was judged wrong for this app: `menu-toggle` on the theme button, which is not a menu. The URL bar and the library search now have visible labels.

---

## Tier 1: broken or misleading

- [x] **The channel page shows every video at once.** Fireship renders 871 rows, a page about 45,000px tall. Add pagination (or "load more") and list summarized videos first, because pending rows have nothing to open. *(seen)*: `templates/channel.html`, `routes_library.py` `channel_page`
- [x] **The channel progress bars mislead.** 1/1 shows a full bar and 50/301 shows a sliver, so small channels look "done". Show "50 / 301" as text, or remove the bar. *(seen, measured: progress-bar)*: `templates/library.html:260`
- [x] **The page scrolls sideways at 320px.** The theme button sits 8px past the screen edge. Tighten the topbar gaps or padding on narrow screens. *(measured: off-viewport)*: `static/app.css` `.topbar-inner`
- [x] **"Not found" pages show raw JSON** (`{"detail":"Canal no encontrado"}`). Add a styled 404 page that uses `base.html`, with a link back to the library. *(seen)*: `app.py` (no exception handler), `routes_library.py:106,135`
- [x] **The jobs page says "No hay trabajos todavía" while the library holds 300+ summaries.** Jobs are only kept in memory. Change the text to "No hay trabajos en esta sesión" and link to the recent summaries. *(seen)*: `templates/partials/jobs_table.html`
- [x] **"Procesar nuevos" and "Reintentar pendientes y fallidos" send identical requests.** Give the retry button its own mode, or remove it. *(code)*: `templates/channel.html:90-91`, `routes_jobs.py` `create_job`
- [x] **The settings "Guardar" button has square corners.** It uses `btn-primary` without `.btn`. *(seen, code)*: `templates/settings.html:388`
- [x] **The video limit is cleared whenever the URL changes.** The URL check replaces `#limit-field` with an empty input on every keystroke. *(code)*: `templates/partials/detect.html:540`
- [x] **Nothing visibly happens after a click.** Buttons have no loading or disabled state, so they can be double-clicked into duplicate jobs. Add `hx-disabled-elt` / `hx-indicator`, or disable the button on submit. *(code)*: command bar, settings, relabel forms
- [x] **Forms have no status line.** Add a `role="status"` line so that sending, sent and errors are read out by screen readers. *(measured: form-fields)*
- [x] **"1 RESUMIDOS"**: the plural is wrong in the channel counts. *(seen)*: `templates/library.html:257`, `templates/channel.html:64`

## Tier 2: layout and hierarchy

- [x] **On mobile, the first screen of a video page has no summary.** It is filled by metadata, 7 tags, Editar, Reclasificar, the AI's reason for the category, two buttons and a warning. Move the tags and actions into a single toolbar or "⋯" menu. *(seen)*: `templates/video.html`, `templates/partials/labels_block.html`
- [x] **The AI's reason for the category shows by default**, as 11px grey mono text that fails contrast. Show it only on hover or while editing. *(seen, measured)*: `templates/partials/labels_block.html:707`
- [x] **Reorder the home page.** Today, 35 tags push the channels below the first screen, and on mobile you scroll past about 40 tags first. New order: URL bar, then recent summaries, then channels, with filters in a collapsed bar. *(seen)*: `templates/library.html`
- [x] **Move "Clasificación con IA" off the home page.** It sits 245px away from the content it acts on. Put it on the channel page or in settings. *(measured: stranded-action)*
- [x] **Left edges don't line up.** Headings start at 204px, but row text starts at 212px because of the rows' 8px side padding. The video page's meta row is also 8px off. Remove the side padding and extend the hover background with a negative margin instead. *(measured: off-grid)*: `.lib-row`, `.lib-metarow` in `static/app.css`
- [x] **The recent-summary descriptions are cut to one line** (7 descriptions lose about 987px of text each). Allow 2 lines with `-webkit-line-clamp: 2`. *(measured: cut-text)*: `.lib-idea`
- [x] **Overview paragraphs are grey while key points are white.** Use the same text colour in both. *(seen)*: `.prose` in `static/app.css`
- [x] **Raise the reading text to 16px on the video page** (12 of 13 paragraphs are 15px). This departs from DESIGN.md (15px); update the design doc if adopted. *(measured: body-size)*
- [x] **Timestamps end up alone on the last line** (for example, a line holding only "8:14"). Add `text-wrap: pretty` and keep each group of timestamp chips on one line. *(measured: orphan, seen)*
- [x] **The same information appears twice on the video page.** The VIDEO badge and "21m → 3m lectura" show in both the meta row and the card header. The VIDEO badge also says nothing, since video is the only kind of source. *(seen)*: `templates/video.html:407-411`, `:461-462`
- [x] **The search box doesn't match what it searches.** It sits under "Canales" but searches videos, its placeholder ("título, etiqueta") and `aria-label` ("título") disagree, and with a category or tag filter on it only matches titles. *(code)*: `templates/library.html:226`, `routes_library.py:60`
- [x] **The settings save bar covers the next card's heading.** Add space at the bottom of the form, or a soft fade above the bar. *(seen)*: `.save-bar`
- [x] **The mini player covers content** at medium widths and on mobile. Add bottom padding to the page while the player is open. *(code, seen)*: `static/player.js`, `.mini-player`

## Tier 3: one consistent look

- [x] **The same outline button comes in two heights** (26px "Editar", 34px "Ver en YouTube"). Settle on two sizes and use them everywhere. *(measured: button-styles)*
- [x] **Chips look too much like buttons.** There are three button styles on one screen (pill chips, outline buttons, primary). Make filter chips clearly selectable: lower contrast, border only on hover or when active. *(measured: button-styles)*
- [x] **The theme button falls back to Arial.** Add a global `button { font: inherit; }`. *(measured: nav-family)*
- [x] **Write labels the same way everywhere.** "VIDEO" vs "Vídeo"; English "Harness", "Timeout" and "BIN: ENCONTRADO" in a Spanish UI; ALL-CAPS counts next to sentence case; raw ISO dates (`updated_at[:10]`) next to `date_label`. *(seen, code)*
- [x] **Start button labels with a verb**: "Sintetizar" → "Resumir vídeo"; "Opciones" → "Opciones avanzadas". *(measured: copy-buttons)*
- [x] **Use one dialog for confirmations.** Reclassifying uses the browser's built-in `confirm()`, but Regenerar uses a styled `<dialog>`. Use the dialog for both. *(code)*: `templates/partials/relabel.html`, `templates/partials/labels_block.html`
- [x] **Add a "follow the system" theme option.** After one click, the OS preference is ignored from then on. *(code)*: `templates/base.html`

## Tier 4: accessibility

- [x] **Grey text fails contrast.** `#71717A` measures 4.1:1 on the canvas and 3.8:1 on cards (needs 4.5:1); it is used for 50+ elements (eyebrows, counts, chip numbers, footer). Raise dark-mode muted text to about `#8B8B94`. *(measured: text-contrast)*: `--text-muted`
- [x] **Light-mode grey text is worse** (`#A1A1AA` on `#FAFAFA`, about 2.5:1). Use about `#71717A`. *(code)*
- [x] **Green text on light green fails in light mode** ("Resumido" badges, active chips). Use `#059669` for that text. *(code)*
- [x] **Timestamp chips are 40×19px and only 4px apart**, so a thumb hits the wrong one. Give them a 44px tap area with a transparent `::before` on touch screens. *(measured: tap-size)*: `.chip-ts`
- [x] **Filter chips (25–27px), small buttons (26px), the theme button (38px) and "Opciones" (26px) are under 44px** on touch screens. *(measured: tap-size)*
- [x] **Add a skip link** as the first item a keyboard user reaches. *(measured: skip-link)*: `templates/base.html`
- [x] **The URL bar shows no change when tabbed to.** Because it is autofocused, its focus glow is already on at load. *(measured: focus-visible)*
- [x] **The Síntesis/Transcripción tabs need keyboard support**: arrow keys, `tabindex` handling, and the open tab in the URL (`#transcripcion`). *(code)*: `static/player.js`
- [x] **Announce live updates.** Add `aria-live` to the jobs table, the job state and the nav activity count; the count currently shows a bare number with the label only in `title`. *(code)*
- [x] **The theme button should state its state** with `aria-pressed`. *(code)*

## Tier 5: motion and press feedback

The current motion is restrained, and the checker passed hover, reduced motion and no scroll-linked motion. What's missing is feedback at the moments that count.

| Done | Before | After | Why |
| --- | --- | --- | --- |
| [x] | No `:active` on `.btn` / `.btn-primary` | `transform: scale(0.97)`, `transition: transform 160ms cubic-bezier(.23,1,.32,1)` | A click currently gives no physical response |
| [x] | Submit buttons stay the same while the request runs | `hx-disabled-elt="this"` plus a spinner in place of the arrow icon | Shows the request is running and prevents duplicate jobs |
| [x] | Mini player appears instantly | Enters with `@starting-style` (opacity 0, `translateY(8px)`) over 200ms ease-out; leaves in 150ms | It appears from nowhere; leaving should be faster than entering |
| [x] | `<dialog>` opens with no animation | Scales from `.96` with opacity over 200ms ease-out, centred; backdrop fades in | An abrupt modal feels broken; dialogs are rare enough to animate |
| [x] | `tr:hover`, `.lib-row:hover` apply on every device | Wrap in `@media (hover: hover) and (pointer: fine)` | On phones the highlight stays stuck on the row you tapped |
| [x] | Options chevron flips instantly | `transition: transform 150ms ease-out` | A small sign that the panel opened |
| n/a | Linked rows: background change only on hover | Keep as is (no lift or zoom) | Marketing-style card lifts would be noise in dense lists |
| n/a | Tabs, filter changes, live job updates | No animation | Used constantly; animation would make the app feel slower |

## Tier 6: bigger UX wins

- [x] **Tell the user when a URL has already been done.** The URL check only says "Vídeo" or "Canal". Show "Ya resumido · Abrir" (or "N vídeos nuevos" for a channel) before offering to regenerate, to avoid re-runs that cost the user's plan quota. *(code)*: `routes_jobs.py` `detect`, `templates/partials/detect.html`
- [x] **Show progress on running channel jobs** ("12/40 · 2 fallidos"); today only the log moves until the job ends. *(code)*: `templates/job.html`, `templates/partials/job_state.html`
- [x] **Show the video or channel title in the jobs list** instead of the raw URL, and add a date or relative time ("hace 3 min"). *(code)*: `templates/partials/jobs_table.html`
- [x] **Show job errors inline on the home page.** A failed start currently redirects to `/nuevo`. *(code)*: `routes_jobs.py` `_form_page`
- [x] **Simplify label editing.** Replace "Categoría" + "Nueva categoría" with one input with suggestions (`<datalist>`), and use removable chips for tags instead of comma-separated text. *(code)*: `templates/partials/labels_block.html`
- [x] **Add search to the transcript**, and link cited segments back to the summary points that cite them. *(code)*
- [x] **Add sorting to the channel and filter tables**, and consider thumbnails. *(code)*

---

## Suggested order

1. **Quick fixes:** the 320px overflow, the duplicate channel buttons, "Guardar", the limit field, the plural, `button { font: inherit }`, and the press and disabled-state rows of the motion table.
2. **Colour tokens:** grey and green contrast in both themes (one change to `:root` / `[data-theme="light"]`).
3. **Structural work:** channel pagination, progress as text, the mobile video page, home page order, edge alignment, the 404 page.
4. **Tier 6** UX features.
