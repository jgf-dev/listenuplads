# Architecture

`listenuplads` consists of a framework-free TypeScript PWA (`src/`) plus an offline Python audio production and quality-control pipeline (`pipeline/`).

## Frontend PWA (`index.html`, `src/`)

The app mounts into `#app` (`index.html`) without a UI framework. Every module manipulates native DOM elements (including `<dialog>` modals) and reads CSS custom properties (`var(--token-*)`) injected at boot.

### Boot Sequence (`src/main.ts`)

1. **Design tokens:** Calls `getThemeCssVariables()` from `src/tokens.ts` and injects a `<style id="lul-theme-tokens">` tag into `document.head` before first paint.
2. **Locale initialization:** Resolves initial locale via `detectInitialLocale()` (`src/i18n.ts`), sets `<html lang>`, and binds the header language toggle (`en` / `fr`).
3. **Shell layout:** Renders the header (wordmark, tagline, age-status pill, language switch), hero promo banner (`/images/listen-up-lads-promo.jpg` over `listen-up-lads-texture.jpg` body texture), `#discovery-root`, `#player-root`, VIP CTA button, and footer.
4. **Age gate selection:** Reads `?region=` from `window.location.search` and evaluates `requiredTierForRegion(regionHint)` (`src/trust/age-assurance.ts`) to mount either the Tier-2 `StatutoryAgeGate` or the Tier-1 `AgeGateModal`.
5. **Surface wiring:** Instantiates `AudioPlayer`, `DiscoveryFilters` (wired to `player.setCatalog(filtered)`), and `CheckoutModal`. Subscribes to `onLocaleChange` so shell and child surfaces re-render live on language switches.
6. **Dev/test handles:** Attaches `__player`, `__discovery`, `__checkout`, and `__setLocale` to `window`.

### Core Modules

#### Catalog (`src/catalog.ts`)

- Exports `CATALOG: Track[]` (12 entries: rows 1–5 seeded from pilot production masters; rows 6–12 metadata-complete entries queued for mastering).
- Each track carries facet metadata (`tropes`, `audioStyle`, `heatIndex`, `durationSec`), cover path (`/covers/story-*.svg`), audio URL (`/audio/*.mp3`), and an optional `aftercare` pairing (`{ src, title }` or `null`).

#### 4-Way Discovery Filters (`src/discovery/`)

- `types.ts`: Defines the four filter facets:
  - `DurationTierId`: `"quick"` (<10 min), `"standard"` (10–20 min inclusive), `"deep"` (>20 min)
  - `TropeShelfId`: `"rivals"`, `"proximity"`, `"lockerRoom"`, `"protector"`, `"taboo"`
  - `AudioStyleId`: `"soundscape"`, `"whisper"`, `"dualPov"`, `"raw"`
  - `HeatIndex`: `1 | 2 | 3 | 4 | 5`
- `logic.ts`: Pure headless filter engine (`OR` within a facet group, `AND` across groups).
- `DiscoveryFilters.ts` / `discovery.css`: Floating pill rail with removable active chips and a `<dialog>` filter drawer displaying live match counts before applying.

#### Audio Player & Aftercare (`src/player/`)

- `audio-player.ts` / `player.css`: Full player surface with cover art, scrubber, `±15s` seek (`SEEK_STEP_SEC = 15`), playback speeds (`1`, `1.25`, `1.5`, `2`), sleep timer (`off`, `15m`, `30m`, `45m`, `End of track`), and filterable story shelf.
- `logic.ts`: Pure helpers for time formatting, clamping, skipping, progress calculation, sleep-timer deadlines, and wraparound track indexing.
- `aftercare.ts`: Pure logic for the dual-state Aftercare/Warmth toggle (`canAftercare`, `resolveToggle`, equal-power `crossfadeGains`, `CROSSFADE_MS = 400`). Transitions `--token-accent-dynamic` between lavender and amber; unpaired tracks (`aftercare: null`) render the toggle disabled with a tooltip instead of hiding it.
- `media-session.ts`: Lockscreen metadata, cover artwork, and OS transport handlers via `navigator.mediaSession`, guarded for unsupported browsers.
- Telemetry note: `posthog-js` and `src/player/telemetry.ts` were removed in PR #5; telemetry hooks in `src/player/audio-player.ts` remain commented out.

#### Trust Surfaces & Two-Tier Age Assurance (`src/trust/`)

- `AgeGateModal.ts` (Tier 1): Self-declaration 18+ `<dialog>` persisted in `localStorage`.
- `age-assurance.ts` (Tier 2): Provider integration seam (`AgeAssuranceProvider.verify() -> AnonymousAgeToken -> unlock`) managed by `AgeAssuranceService` and `StatutoryAgeGate`. Stores only `{ token, expiresAt }` (no identity data). `STATUTORY_REGIONS` currently covers `GB`, `FR`, `US-TX`, `US-LA`, `US-UT`, `US-VA`, `US-AR`, `US-MT`, and `US-NC`. Ships with `StubAgeAssuranceProvider` (clearly labelled in UI copy; no live provider connected).
- `GeoblockNotice.ts`: Full-screen regulatory restriction notice component.
- `CryptoTrustPayment.ts`: 4-step crypto checkout state machine (`select_currency` -> `awaiting_payment` -> `detected_mempool` -> `confirmed_active`) for `USDT`, `SOL`, `BTC`, `ETH`, and `LTC` with `"modal"` or embedded `"panel"` chrome and dev/test simulation buttons.

#### Split Checkout (`src/checkout/`)

- `logic.ts`: Tab state machine (`"card"` default primary rail, `"crypto"` secondary rail).
- `CheckoutModal.ts` / `checkout.css`: Single `<dialog>` combining the Card rail (discreet billing descriptor `LUL MEDIA QC`, processor handoff stub CTA) and the Crypto rail (embeds `CryptoTrustPayment` in `"panel"` mode).

#### Bilingual i18n (`src/i18n.ts`)

- Maintains mirrored `en` and `fr` string tables with dotted key lookup (`t(key, ...args)`), English fallback, `localStorage` persistence, and `onLocaleChange` listeners.

### Browser Storage & Query Seams

| Seam           | Key / Parameter                 | Purpose                                                                       |
| -------------- | ------------------------------- | ----------------------------------------------------------------------------- |
| `localStorage` | `listenuplads_locale_v1`        | Persisted UI locale (`"en"` or `"fr"`)                                        |
| `localStorage` | `listenuplads_age_confirmed_v1` | Tier-1 self-declaration confirmation (`"true"`)                               |
| `localStorage` | `listenuplads_age_token_v1`     | Tier-2 anonymous attestation JSON (`{ token, expiresAt }`)                    |
| URL query      | `?region=<CODE>`                | Dev/testing region override for `requiredTierForRegion()` (e.g. `?region=GB`) |

## Audio Production Pipeline (`pipeline/`)

Offline Python scripts that generate, master, and validate story audio:

- `tts_orchestrator.py`: End-to-end scene orchestration (provider routing, 2-speaker transcript splitting, stitching, sound-design mixing, QC validation).
- `gemini_tts_client.py`: Google Gemini TTS client (`gemini-3.1-flash-tts-preview`), speaker parsing, 2-speaker speech config enforcement, and male-only casting guardrails.
- `fish_audio_client.py`: Fish Audio REST TTS client (`/v1/tts`, default model `s2.1-pro-free`).
- `openrouter_client.py`: OpenRouter chat-completions client (`google/gemini-2.5-flash`) for canonical Director's Chair prompt generation.
- `mastering.py`: Dual-pass EBU R128 loudness normalization (`-15.8 LUFS` / `-1.2 dBTP` target bus), multi-part stitching, procedural ambience/SFX generators, and sidechain-ducked ambience/music/SFX mixing via `ffmpeg`.
- `qc_harness.py`: Automated EBU R128 loudness (`-16.0 ± 1.5 LUFS`), true peak (`<= -1.0 dBTP`), LRA (`<= 12.0 LU`), silence gap (`<= 2.5s`), spectral balance, and inter-scene drift checks.
- `casting_matrix.json`, `produce_pilot_deliverables.py`: Voice archetype definitions and pilot deliverable producer script.

See [../pipeline/story_builder_audit_and_tts_strategy.md](../pipeline/story_builder_audit_and_tts_strategy.md) and [../pipeline/human_rubric.md](../pipeline/human_rubric.md) for pipeline strategy and editorial evaluation details.
