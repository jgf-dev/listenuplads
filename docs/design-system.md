# Design System

## Canonical Tokens (`src/tokens.ts`)

The live application uses the **Nocturnal Chamber** dark palette defined in `src/tokens.ts` (`listenupladsTheme` and `sharedTokens`):

- **Surfaces:** `--token-bg-app` (`#0A070F`), `--token-bg-card` (`#15101F`), `--token-bg-elevated` (`#201830`), `--token-border-subtle` (`#2D2342`)
- **Accents:** `--token-accent-primary` (`#D8B4FE`, Electric Lavender), `--token-accent-secondary` (`#FF6EA9`, Hot Magenta), `--token-accent-warmth` (`#FBBF24`, Amber Gold for Aftercare / crypto rail), `--token-accent-dynamic` (registered `<color>` custom property that crossfades between primary lavender and Aftercare amber)
- **Typography:** `--token-font-sans` (`Outfit, Inter, system-ui, -apple-system, sans-serif`), `--token-font-display` (`"Fraunces", Georgia, serif`), `--token-font-mono`, and FR-safe responsive chip sizing (`--token-text-chip: clamp(13px, 3.6vw, 14px)`)
- **Accessibility & Motion:** `--token-touch-min: 44px`, focus ring token, and shared spacing/radius/easing variables

`getThemeCssVariables()` emits the `:root` block and is injected into `<head>` by `src/main.ts` before first paint.

> **Historical style references:** `src/tokens.css` retains an earlier palette derived from `concepts/fable.css`, and `concepts/` holds standalone visual explorations (`astra`, `fable`, `muse`). The active PWA consumes `--token-*` variables from `src/tokens.ts`.

## Design-System Sync (`.ds-sync/` & `ds-bundle/`)

The repo includes a `cc-design-sync` toolkit under `.ds-sync/` and a generated tokens-and-CSS bundle under `ds-bundle/` targeting `claude.ai/design`:

- **`.ds-sync/package.json`:** Isolated converter dependencies (`esbuild`, `ts-morph`, `@types/react`), separate from the root `package.json`.
- **`.ds-sync/emit-tokens.mjs`:** Emits the static `--token-*` CSS from `src/tokens.ts` to a specified output file:
  ```sh
  node .ds-sync/emit-tokens.mjs ds-bundle/tokens/tokens.css
  ```
- **`.ds-sync/package-build.mjs`, `package-validate.mjs`, `resync.mjs`, `lib/*`, `storybook/*`:** Converter, validator, resync driver, and Storybook comparison harness (full workflow documented in [.ds-sync/storybook/SKILL.md](../.ds-sync/storybook/SKILL.md)).
- **Font extraction (`.ds-sync/lib/css.mjs`):** `extractFonts` and `rewriteBundleFontFaces` copy `@font-face` font files into `fonts/`, deduplicate colliding basenames by content bytes (suffixing distinct files as `<stem>-2<ext>`, `<stem>-3<ext>`, etc.), and track mappings via `urlMap`. Covered by `node --test tests/test_ds_sync_css_fonts.test.mjs`.
- **`ds-bundle/`:** Emitted static design-system output (`styles.css`, `tokens/tokens.css`, `_ds_bundle.css`, `_ds_bundle.js` exposing an empty `window.ListenUplads` namespace since the app uses vanilla TypeScript DOM rather than React components, and `_ds_needs_recompile`).
