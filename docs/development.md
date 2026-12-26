# Development

## Prerequisites

- **Node.js** and **npm** (`>= 11.19.0`, declared in `package.json`)
- **Vite+ (`vp`)** global CLI (`vite-plus@1.5.0` pinned in `package.json`; see [AGENTS.md](../AGENTS.md))
- **Python 3** with `pytest`, `ffmpeg`, and `ffprobe` on `PATH` (only required for `pipeline/` and `tests/test_audio_pipeline.py`)

## Setup

```sh
vp install
```

`package.json` defines `"prepare": "vp config"`, and `.vite-hooks/pre-commit` runs `vp staged`, which executes `vp check --fix` on staged files (configured in `vite.config.ts`).

## Scripts & Common Commands

Scripts defined in `package.json` (run via `vp run <script>` so built-in `vp` subcommands do not shadow them):

| Command          | Underlying Script | Purpose                                                       |
| ---------------- | ----------------- | ------------------------------------------------------------- |
| `vp run dev`     | `vp dev`          | Start local Vite+ dev server (with `@cloudflare/vite-plugin`) |
| `vp run build`   | `tsc && vp build` | TypeScript check (`noEmit`) followed by production bundle     |
| `vp run preview` | `vp preview`      | Serve the production build locally                            |
| `vp run prepare` | `vp config`       | Configure Vite+ hooks/tooling                                 |
| `vp run deploy`  | `cf deploy`       | Deploy built Worker + SPA assets to Cloudflare                |

Additional Vite+ built-in commands:

| Command    | Purpose                                                                                               |
| ---------- | ----------------------------------------------------------------------------------------------------- |
| `vp check` | Format check (Oxfmt), type-aware lint (Oxlint + `vite-plus/prefer-vite-plus-imports`), and type-check |
| `vp test`  | Run Vitest unit test suites (`src/**/*.test.ts`)                                                      |
| `vp fmt`   | Format files with Oxfmt                                                                               |

## Testing

The repository has three test runners covering different layers:

1. **Vitest (`vp test`)** — scoped via `vite.config.ts` (`include: ["src/**/*.test.ts"]`):
   - `src/checkout/logic.test.ts`
   - `src/discovery/logic.test.ts`
   - `src/player/aftercare.test.ts`
   - `src/player/logic.test.ts`
   - `src/trust/age-assurance.test.ts`
2. **Node built-in test runner (`node --test`)** — plain `.mjs` suites in `tests/`:
   ```sh
   node --test tests/test_trust_surfaces.test.mjs tests/test_ds_sync_css_fonts.test.mjs
   ```
   - `tests/test_trust_surfaces.test.mjs` — Trust surfaces & tokens (imports TypeScript modules directly via Node's TS stripping)
   - `tests/test_ds_sync_css_fonts.test.mjs` — Font extraction basename deduplication and `@font-face` rewriting in `.ds-sync/lib/css.mjs`
3. **Python pipeline tests (`pytest`)** — requires `ffmpeg` and `ffprobe`:
   ```sh
   pytest tests/test_audio_pipeline.py
   ```

## Local Development Tips

- **Audio assets:** `src/catalog.ts` loads `/audio/*.mp3` and `/audio/aftercare/*.mp3`. Because `*.mp3`, `*.wav`, and `pipeline/artifacts/` are gitignored, place local mastered files under `public/audio/` to test real audio playback.
- **Testing Tier-2 statutory age assurance:** Open the app with `?region=GB` (or another code from `STATUTORY_REGIONS` in `src/trust/age-assurance.ts`) to exercise `StatutoryAgeGate` backed by `StubAgeAssuranceProvider`.
- **Resetting age gates / locale:** Clear `listenuplads_age_confirmed_v1`, `listenuplads_age_token_v1`, or `listenuplads_locale_v1` in `localStorage`.
- **Console handles:** `window.__player`, `window.__discovery`, `window.__checkout`, and `window.__setLocale` are attached in `src/main.ts` for interactive debugging and smoke testing.

## Pipeline Environment Variables

The PWA frontend requires no environment variables. The optional Python scripts under `pipeline/` read the following variables when calling external APIs (without them, `tts_orchestrator.py` falls back to synthetic local audio generation):

| Variable                                        | Default                        | Used By                         |
| ----------------------------------------------- | ------------------------------ | ------------------------------- |
| `GEMINI_API_KEY`                                | `""`                           | `pipeline/gemini_tts_client.py` |
| `GEMINI_TTS_MODEL`                              | `gemini-3.1-flash-tts-preview` | `pipeline/gemini_tts_client.py` |
| `FISH_API_KEY` (fallback: `FISH_AUDIO_API_KEY`) | `""`                           | `pipeline/fish_audio_client.py` |
| `FISH_AUDIO_BASE_URL`                           | `https://api.fish.audio/v1`    | `pipeline/fish_audio_client.py` |
| `FISH_AUDIO_MODEL`                              | `s2.1-pro-free`                | `pipeline/fish_audio_client.py` |
| `OPENROUTER_API_KEY`                            | `""`                           | `pipeline/openrouter_client.py` |
| `OPENROUTER_BASE_URL`                           | `https://openrouter.ai/api/v1` | `pipeline/openrouter_client.py` |
| `OPENROUTER_MODEL`                              | `google/gemini-2.5-flash`      | `pipeline/openrouter_client.py` |

## Spec-Driven Workflow (OpenSpec)

This repo includes OpenSpec scaffolding under `openspec/` (`openspec/config.yaml` using `schema: spec-driven`, `openspec/specs/`, and `openspec/changes/archive/`) along with agent skills in `.agents/skills/openspec*` (`.agents/*` is excluded from Oxlint via `vite.config.ts`).
