# Documentation

Project documentation for `jgf-dev/listenuplads`.

## Guides

- [Architecture](architecture.md) — App shell, catalog, discovery filters, audio player & Aftercare, trust/age-assurance gates, split checkout, EN/FR i18n, and audio pipeline overview
- [Development](development.md) — Prerequisites, `package.json` scripts, Vite+ checks, test suites, local dev seams, pipeline environment variables, and OpenSpec scaffolding
- [Deployment](deployment.md) — Cloudflare Workers (`cf deploy` / `cloudflare.config.ts`), Upsun (`.upsun/config.yaml`), and static/media asset handling
- [Design System](design-system.md) — Nocturnal Chamber tokens (`src/tokens.ts`), `.ds-sync/` pipeline, and `ds-bundle/` output

## Additional In-Repo References

- [Root README](../README.md) — Project overview and quick start
- [AGENTS.md](../AGENTS.md) — Vite+ CLI usage and agent review checklist (also linked at `.github/copilot-instructions.md`)
- [pipeline/story_builder_audit_and_tts_strategy.md](../pipeline/story_builder_audit_and_tts_strategy.md) — Audio pipeline audit, TTS provider strategy, and QC/mastering specifications
- [pipeline/human_rubric.md](../pipeline/human_rubric.md) — 5-point human editorial audio evaluation rubric
- [.ds-sync/storybook/SKILL.md](../.ds-sync/storybook/SKILL.md) — Design-system sync workflow reference
- [openspec/config.yaml](../openspec/config.yaml) — OpenSpec project configuration
