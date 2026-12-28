# walldye site

How walldye.com looks and what it says. The site is made of Fireproof, a design system with its own docs; this file has what walldye adds and the rules of its own. [architecture.md](architecture.md) (The site) covers routing, theming and export internals.

## 1. Principles

- An exhibition catalog in the manner of the 1968 computer-art catalogs: hairline rules instead of cards, type-only chrome, and the plates carry all the color.
- Fireproof first. A control, a heading, a list of facts or a message is a component of Fireproof's with nothing changed. `src/styles/site.css` and a component's own `<style>` are for what Fireproof doesn't have (§4).
- Sizes, spaces and colors are Fireproof's tokens (`--fp-*`). A plate, its crop window and its motif may need a measure of their own; text never does.
- Italic marks titles of works and nothing else.
- No border radius, no drop shadow, no tinted surface to mark state.

## 2. Fireproof

- `@fireproofed/design` is installed from the packed build in `vendor/`. To take a newer one, run `pnpm pack` in Fireproof's `packages/design`, put the file in `vendor/` under a name with its version, change the path in `package.json` and run `pnpm install`.
- `src/layouts/Base.astro` loads `fonts.css` and `core.css`; each Astro component brings its own CSS and script. Its docs start at `node_modules/@fireproofed/design/dist/AGENTS.md`.
- Fireproof's CSS is in layers and `site.css` is in none, so `site.css` wins without extra weight. A rule there may name a component's class (`.fp-checkbox-count`), since those classes are public, but not its inner custom properties (`--_*`).
- Fireproof's fonts are `font-display: optional`: one that isn't there at first paint is not used at all. So `Base.astro` preloads the four files a page can need, the italic only with `italics`.
- What another site could use too belongs in Fireproof and not here.

## 3. Color

`siteTheme()` in `src/lib/theme.ts` makes every color role from the three seeds, with Fireproof's `themeFrom`: each role stands at the same place between ground and text as in Fireproof's own theme, and one that can't be read there moves towards black or white until it can (4.5:1 for text, 3:1 for controls and focus). Under fireproof it gives Fireproof's own colors. The theme boot sets the roles inline on `<html>`, with `data-theme` for the light or dark rules and `prefers-contrast: more` followed.

`--seed-bg`, `--seed-fg` and `--seed-accent` are the raw seeds. They draw only plate grounds and swatches. Without JavaScript the page has Fireproof's own two themes.

## 4. What walldye adds

| Part | Where | Why it is not Fireproof's |
|---|---|---|
| Plate, crop window, motif handle | `PlateBox.astro`, `site.css` | The product itself |
| Versions, chosen by looking | `Controls.astro` | Radios with a picture each; drawn as the small pictures of Fireproof's gallery |
| Dot leaders | `site.css`, `.leader` | A book index's look, for the filter and the picker's themes |
| Swatch buttons | `site.css`, `.themes` and `.presets` | `Swatches` in a button; the chosen one has Fireproof's accent mark under it |
| Filter beside the grid | `site.css`, `#filter` | A panel of Fireproof's (`Popover`) that is a plain part of the page where the page is wide enough |
| Links in the footer on a phone | `site.css`, `SiteLinks.astro` | Fireproof's masthead gives them a row of their own there |
| Line numbers in the source code | `SourceCode.astro` | Fireproof's `Code` has none |

## 5. Layout

- The page is Fireproof's `Page`, at most `--fp-wide` (110rem here) wide, with a gutter. Only a phone has a footer: it holds About and GitHub, which the masthead has everywhere else, so that the header is one row there.
- The index has the filter in the rail at the start and the grid in all of the rest. Where the page has under 67rem the filter is a panel over the grid, and a button at the end of the heading's row opens it. "Show 31 wallpapers" stays at the bottom of the panel and closes it. The active terms then stand above the grid, beside "Clear the filter".
- A grid's columns are at least `--fp-grid-min` wide: wider for the wide shapes, narrower for the tall ones, which take two columns on phones.
- On the detail page the plate spans the content width, capped so that the plate, the title, the attribution and Download fit one screen. On phones a tall shape takes the plate's shape instead, capped the same way. Below it the words are at the left and the controls at the right, in Fireproof's compact density. The controls don't stay in view as a rail of links would: they are taller than most windows.
- Source order is words, controls, notes, so on a phone the export panel comes straight after the words.

| Query | Changes |
|---|---|
| Container 67rem | Fireproof's: the filter stands beside the grid. |
| `max-width: 45rem` | Where Fireproof's masthead would give its links a second row: About and GitHub move to the footer, and the page starts closer to the header. |
| `max-width: 60rem` | The panel goes under the words, the motif's ranges move up to the plate, a tall shape fills the plate, and the crop is shown on a small map in the panel (`NARROW_QUERY` in `src/client/screen.ts`). |
| `max-width: 60rem` and `pointer: coarse` | The index's color row is one line that scrolls sideways. |
| `max-width: 28rem` | "for your screen" is left out beside the first Download, and the filter's 6 shapes stand closer, in one row down to 360px. |
| `max-width: 22rem` | The Filter button and the panel's Clear have no icon. |
| `prefers-reduced-motion: no-preference` | The fade when a plate is recolored. |

## 6. Components

The rules each one keeps; what it does is in its `.astro` file and its client module.

### 6.1 Header and picker

- The theme button shows the preset name, or "custom", next to three swatches; its accessible name starts with the same word and spells out the colors: "fireproof theme: background #1C1B1A, foreground #DAD8CE, accent #CF6A4C" (WCAG 2.5.3).
- A theme from a shared link says so in a `Notice` under the header, with "Keep it" and "Back to yours". The boot decides whether it shows, before first paint.
- An invalid color, once its field is left, gets Fireproof's field error. Low contrast between the seeds is a warning in the text color, so it does not read as a failure. All these messages share one polite live region.

### 6.2 Filter and results

- Set like a book index: checkboxes with dot leaders and counts, lowercase and sorted by label.
- An entry that matches no piece, or a share of them above `NARROW_SHARE`, is left out. A box that would add none is disabled and its count hidden.
- The count beside the heading is the page's one live region: "234" or "4 of 234", with "wallpapers" after it for screen readers.

### 6.3 Plates and the detail spread

- A plate is a `GridTile`: the title is the link, and the picture has the piece's alt text. Attribution and version count follow the title.
- Before JavaScript runs, a plate is an empty box of the grid's shape on `--seed-bg`, and an inline script sets the shape before first paint, so nothing reflows.
- A composed shape sits in a frame in the text color. A cropped one shows the crop window: the same frame with everything outside dimmed by 55% of the ground; the range input stays the keyboard control.
- A piece with a motif has an invisible handle over it on the plate, framed while hovered or touched, with a corner square that resizes the motif about the opposite corner. Only the handle takes `touch-action: none`, and the rest of the plate `pan-y`, so one finger elsewhere scrolls the page and two pinch the motif. The Across, Down and Scale ranges are the keyboard control; on phones they sit just under the plate, which shrinks so they share the first screen with it. Each range's button has a fixed slot, so the range never changes width, and a button that hides under focus hands it to its range.
- Pages fade into each other, as on every site with Fireproof's masthead, and the one plate a link opens or leaves moves to its new place on top of that.

### 6.4 Words, sources and controls

- Attribution: a recreation reads "after {author}, *{title}*, {year}"; an inspiration, when there is no recreation, "inspired by {author}, *{title}*". Several are joined "A, B and C", a repeated author is left out ("Mark Rothko, *No. 61* and *Seagram murals*"), and missing fields are dropped. References and data appear only under Sources.
- The credit is the first fact: "Made with", the model's credit name, or "Made by", the author. A CC0 piece shows no license; a fan work shows the fan-work disclaimer (wallpapers.md, Licensing).
- Sources are numbered, with no kind label; a topic stands in a title's place, in roman.
- Download says the format and size after it ("PNG, 2560×1440"), then "for your screen" when it is. The page starts on the visitor's screen size as PNG. It is an `Action` under the title and the page's one primary button in the panel.

### 6.5 Source code

- `design.py` is in a disclosure that starts closed, with Fireproof's syntax colors and line numbers. The two commands under it are `Command`s, and the second follows the theme, shape and version on the page.

### 6.6 About and 404

- About: a few short paragraphs. No piece counts, colophon or font credits.
- The 404 page: "Not found", one sentence and a link to the index.

### 6.7 Forced colors and no JavaScript

- Fireproof draws its own parts in forced colors. `site.css` redraws the crop window, the handles and the mark under a chosen swatch button.
- `@media (scripting: none)` hides every control that needs JavaScript. Plates take fireproof's ground, because the `<noscript>` image is always the fireproof template.

## 7. Voice

Visible copy is the page text, aria-labels, alt text and meta descriptions, plus what each wallpaper supplies. The word rules, the banned terms and their enforcement are in wallpapers.md (Copy); this section adds the site's voice.

- Use the words a visitor would use: theme, colors, shape, your screen, versions, source code.
- UI text is a label or one plain sentence. No semicolon chains or "a · b · c" strings; a middle dot only separates buttons.
- No hint lines and no readouts the visitor did not ask for: no keyboard hints, contrast ratios, light or dark mode, or how closely an export matches the screen.
- Licenses are named once, on About; only a piece under another license says anything on its own page.
- Filter entries, sort options and "clear" are lowercase; headings, buttons and messages are in sentence case.

## 8. Rejected patterns

Beyond what §1 and §7 rule out:

- Hero sections, taglines with calls to action, cards, gradient text, pill chips, plate numbers, a footer beyond the phone's two links.
- Full capitals for headings or acronyms.
- Focus suppression without a replacement.
- `display: none` on a live region at any width.
- A `<div>` with `aria-label` (the name is dropped), an `aside` for primary controls, unnamed `fieldset`s.
- `maxlength` on the hex fields: it truncates a pasted token before any handler runs.
- `content-visibility` with an intrinsic inline size: the grid track could no longer shrink to 320px (WCAG 1.4.10). It also clips a focus ring that stands outside the tile, hence the `overflow-clip-margin`.
- Cropping a plate to fit the grid. A plate cropped to the Shape the visitor chose shows what that export would be, and is not this.
- Inline SVG plates (architecture.md, Recoloring).
- A detail image with `alt=""` plus `aria-describedby`: an empty alt makes the image presentational, and the description goes with it.
