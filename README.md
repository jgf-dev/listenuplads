# Listen Up Lads (`listenuplads`)

Web-first, framework-free TypeScript PWA for adult erotic audio stories (bilingual EN/FR), paired with a Python audio production and QC pipeline (`pipeline/`) and a design-system sync toolkit (`.ds-sync/`, `ds-bundle/`).

## Tech Stack & Prerequisites

- **Frontend:** Vanilla TypeScript (`~6.0.2`), Vite+ (`vite-plus@1.5.0`, `vp` CLI), `@cloudflare/vite-plugin`, zero runtime npm dependencies (`"dependencies": {}`)
- **Deployment:** Cloudflare Workers static SPA via `cf deploy` (`cloudflare.config.ts`); an Upsun config (`.upsun/config.yaml`) is also checked in
- **Audio Pipeline (optional):** Python 3 with `ffmpeg` and `ffprobe` on `PATH` for mastering, QC, and `tests/test_audio_pipeline.py`
- **Prerequisites:**
  - Node.js with `npm >= 11.19.0` (per `package.json` `engines`)
  - [Vite+](https://viteplus.dev/guide/) (`vp` CLI)

## Quick Start

Install dependencies:

```sh
vp install
```

Run the local development server:

```sh
vp run dev
```

Run formatting, linting, and type-checking:

```sh
vp check
```

Build for production (`tsc && vp build`) and preview locally:

```sh
vp run build
vp run preview
```

Run tests:

```sh
# Colocated Vitest suites (src/**/*.test.ts)
vp test

# Node built-in test runner suites
node --test tests/test_trust_surfaces.test.mjs tests/test_ds_sync_css_fonts.test.mjs

# Python audio production & QC pipeline tests (requires ffmpeg/ffprobe)
pytest tests/test_audio_pipeline.py
```

> **Local audio files:** `src/catalog.ts` references mastered tracks under `/audio/*.mp3` and `/audio/aftercare/*.mp3`. Audio files (`*.mp3`, `*.wav`, `pipeline/artifacts/`) are gitignored. Place local masters in `public/audio/` to play audio locally; on a fresh clone the player displays its load-error state by design.

## Deployment

The primary deployment target is **Cloudflare Workers** with SPA asset handling configured in `cloudflare.config.ts` (`worker.name: "listenuplads"`, `assets.notFoundHandling: "single-page-application"`):

```sh
vp run build
vp run deploy
```

`vp run deploy` invokes `cf deploy` (defined in `package.json`). See [docs/deployment.md](docs/deployment.md) for Cloudflare Workers and Upsun details.

## Repository Layout

| Path                                                           | Purpose                                                                                                                                                       |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `index.html`, `src/`                                           | Vanilla TypeScript PWA (shell, catalog, 4-way discovery filters, audio player + Aftercare, split checkout, two-tier age assurance, EN/FR i18n, design tokens) |
| `public/`                                                      | Static assets (`manifest.webmanifest`, `favicon.svg`, `icons.svg`, story covers `covers/story-1.svg`–`story-5.svg`, promo/texture images)                     |
| `tests/`                                                       | `node --test` suites (`test_trust_surfaces.test.mjs`, `test_ds_sync_css_fonts.test.mjs`) and Python pipeline suite (`test_audio_pipeline.py`)                 |
| `pipeline/`                                                    | Python audio production, EBU R128 mastering (`mastering.py`), QC harness (`qc_harness.py`), TTS/LLM clients, casting matrix, and audio docs                   |
| `.ds-sync/`, `ds-bundle/`                                      | Design-system sync scripts (`.ds-sync/`) and emitted tokens/CSS bundle (`ds-bundle/`)                                                                         |
| `openspec/`, `.agents/`                                        | OpenSpec spec-driven workflow config (`openspec/config.yaml`) and agent skills                                                                                |
| `concepts/`                                                    | Early standalone HTML/CSS/JS visual explorations (`astra`, `fable`, `muse`)                                                                                   |
| `cloudflare.config.ts`, `vite.config.ts`, `.upsun/config.yaml` | Build, lint/test, Cloudflare Workers, and Upsun configuration                                                                                                 |
| `AGENTS.md`                                                    | Vite+ toolchain guidelines for coding agents (symlinked at `.github/copilot-instructions.md`)                                                                 |

## Documentation

- [docs/README.md](docs/README.md) — Documentation index
- [docs/architecture.md](docs/architecture.md) — Frontend architecture, feature modules, i18n, and browser storage seams
- [docs/development.md](docs/development.md) — Local workflow, package scripts, test runners, pipeline env vars, and OpenSpec
- [docs/deployment.md](docs/deployment.md) — Cloudflare Workers (`cf deploy`) and Upsun deployment configuration
- [docs/design-system.md](docs/design-system.md) — Canonical tokens, `.ds-sync/` toolkit, and `ds-bundle/` output
