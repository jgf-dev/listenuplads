# Deployment

## Cloudflare Workers (Primary)

The production PWA deploys to Cloudflare Workers as a static single-page application using the `cf` CLI (`cf@^1.0.0-beta.28`) and `@cloudflare/vite-plugin` (`vite.config.ts`).

### Configuration (`cloudflare.config.ts`)

- `worker.name`: `"listenuplads"`
- `worker.compatibilityDate`: `"2026-11-04"`
- `worker.observability.enabled`: `true`
- `worker.assets.notFoundHandling`: `"single-page-application"`

### Build & Deploy Commands

```sh
vp run build   # runs: tsc && vp build
vp run deploy  # runs: cf deploy
```

Ensure you are authenticated with Cloudflare (`cf`) before deploying. On GitHub, `Workers Builds: listenuplads` runs automatically as a check on branches and PRs.

## Upsun (`.upsun/config.yaml`)

The repository also includes `.upsun/config.yaml` for deploying `applications.listenuplads` (`type: nodejs:26`, `build.flavor: none`):

- **Build hook:** Installs Vite+ from `https://vite.plus`, sources `/app/.config/vite-plus/env`, and runs `npm ci --omit=dev` followed by `npm run build`.
- **Web root:** Serves static files from `dist` with `index: [index.html]`, `scripts: false`, 24-hour default cache headers, and 4-week cache headers for `.css`, `.js`, `.gif`, `.jpg`/`.jpeg`, `.png`, `.svg`, and `.webp` assets.

## Static Assets & Media

- Tracked public assets in `public/` (`manifest.webmanifest`, `favicon.svg`, `icons.svg`, `covers/story-1.svg`–`story-5.svg`, `images/listen-up-lads-promo.jpg`, `images/listen-up-lads-texture.jpg`) are included in the static build output.
- Audio files (`*.mp3`, `*.wav`, `pipeline/artifacts/`) are excluded via `.gitignore` and are not bundled from git; production audio under `/audio/*.mp3` and `/audio/aftercare/*.mp3` must be supplied from external media storage or added outside version control.
