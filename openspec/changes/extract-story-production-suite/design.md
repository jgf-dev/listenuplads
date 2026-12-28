# Design

## Context

See proposal.md - Why. Three independent codebases hold complementary pieces:

| Source | Reusable pieces | Coupling to remove |
|---|---|---|
| `listenuplads/pipeline/` | Scene orchestration, casting matrix, Gemini/Fish/OpenRouter clients, dual-pass EBU R128 mastering, ambience/SFX mixing, QC harness | Flat scripts with `sys.path` bootstrapping, output paths relative to CWD, demo-only `produce_pilot_deliverables.py` |
| `story-builder/src/storybuilder/{agents,genai}` | `story_analyzer` and `scene_writer` prompts and schema; a Cartesia prompt pack (markdown parser, emotion analyzer, prompt formatter); speaker/character chunking; Cartesia and Gemini speech clients; wave writer | Google ADK runtime, Vertex project and agent-engine IDs, OTEL setup at import, story-database file tools |
| `story-analysis/pipeline/micro_drama` | `TTSEngine` protocol, Edge/Gemini engines, per-line timing `AudioComposer`, `CaptionStyler` (ASS/SRT), `VideoCompositor` and FFmpeg renderer | `pipeline.micro_drama.*` absolute imports, `CASTS_PATH` pointing into repo `samples/`, fonts hardcoded to system DejaVu paths |

Facts that shape the plan:

- The only content-filter configuration in the three sources is the `story-builder` writing agents' setting of every Gemini harm category to off. None of the three Gemini speech clients sends safety settings.
- Google's OpenAI-compatible docs list `safety_settings` as an images-only `extra_body` parameter, so the agents cannot send those settings through the compatibility surface.
- `split_prompts.py`, the chunking logic that `story-builder`'s tests exercise, is not in that repository's tracked tree and is not present on this machine.
- `story-analysis/docs/plans/micro-drama-extraction.md` already records that nothing outside `pipeline/micro_drama/` and its tests imports it, and that non-Python video tools read the exported script JSON.
- `pipeline/tts_prioritizer.py` and `insights/tts_audition.py` in `story-analysis` rank and audition stories for the analysis product (the audition shells out to piper/espeak). They are not production code and stay.

## Goals / Non-Goals

**Goals:**
- One installable package with a CLI covering: story → script → speech → master → (optional) video.
- Reconcile the three overlapping implementations into one model of a production.
- Leave each origin repository smaller and green once the port is pushed.

**Non-Goals:**
- Wiring the package into any origin repo, or uploading outputs automatically.
- Hosting a service, queue, or web UI.
- Changing the casting rubric, or adding content-filter settings to the Gemini speech clients.
- Moving non-Python video tools; they keep reading the exported script JSON.

## Decisions

### D1. One production model, three thin entry points

A single `Production` data model (script → lines → clips → master → video) is the spine. `listenuplads`' `SceneSpec`, `story-builder`'s prompt schema, and `story-analysis`' `MicroDramaScript` all map onto it. The exported script JSON keeps the `MicroDramaScript.to_dict()` shape, because non-Python video tools already read it.

- **Why:** The three script formats differ mostly in field names; one model lets the same mastering, QC, captions and video stages serve every entry point.
- **Alternative rejected:** Keep three pipelines side by side behind one package. That preserves the drift the migration is meant to end.

### D2. Script preparation is a fixed sequence of structured-output calls, not an agent runtime

The `story-builder` root agent existed to read a story from a directory and to write and split scene files through tools. In the suite those steps are deterministic: the story is a CLI input, scene files become the exported script, and splitting moves to synthesis (D4). What remains of the agents is two prompt packs, each a fixed sequence of structured-output calls:

- `gemini-tts`: story analyzer → scene writer, producing the canonical prompt schema.
- `cartesia`: markdown parser → emotion analyzer → prompt formatter.

- **Why:** The tool loop was the least portable part and made no decision a fixed sequence cannot make. The two sub-agents were already single-turn.
- **Alternative rejected:** Port the ADK runtime. It would carry Vertex IDs and import-time OTEL setup into the suite for no gain.

### D3. One `TTSEngine` protocol; providers become adapters

Adopt `story-analysis`'s `TTSEngine` (async, returns duration per line) as the contract. Adapters: Gemini (merged from all three), Edge, Fish, Cartesia.

- **Why:** It is the only existing contract that already returns per-line timing, which captions and stitching need.
- **Alternative rejected:** `listenuplads`' chunk-level client calls. No per-line timing, and it hardcodes the two-voice chunking into the orchestrator.

### D4. Reconcile synthesis by chunking strategy, not by provider

Gemini's multi-speaker limit is handled at the chunking layer (`story-builder`'s `split_prompts` logic, 2 speakers / 1800 chars). Single-line engines (Edge, Cartesia) synthesize line by line. The orchestrator asks the engine which mode it supports.

- **Why:** Chunking is a provider constraint, not a production rule. Keeping it per-engine avoids forcing line-by-line engines to pad speakers (the "Dummy speaker" hack in `story-builder`).

### D5. Mastering and QC come from `listenuplads`; timing comes from `story-analysis`

Dual-pass EBU R128 mastering, ambience/SFX ducking, and the QC harness (`ProductionTarget`) are kept as the mastering stage. Per-line timing from `AudioComposer` feeds the stitcher so gaps are measured from real clip boundaries rather than detected after the fact.

- **Why:** `listenuplads` mastering is the only implementation with verified QC targets; `story-analysis` timing is the only one with real per-line offsets.
- **Alternative rejected:** `story-analysis`'s `normalise_in_place` per-clip normalization. It cannot enforce integrated loudness across a whole master.

### D6. Video is a separate stage over exported assets

`VideoCompositor`, `CaptionStyler`, and the FFmpeg renderer become a `VideoStage` that takes a script file, an audio file, and a style configuration. It does not require the audio to have been produced in the same process.

- **Why:** The proposal makes audio the primary deliverable; video is optional. Decoupling lets either stage run alone.
- **Resource relocation:** Casts, social handles and brand text move from `samples/micro_drama_casts.json` and hardcoded values into package data. DejaVu fonts are bundled with their licence, replacing the hardcoded `/usr/share/fonts/truetype/dejavu/` paths.

### D7. File-based handoff; no origin-repo integration

Outputs are plain WAV/MP3/MP4/ASS/SRT/JSON in a run directory. Nothing is imported by `listenuplads`, `story-builder`, or `story-analysis`.

- **Why:** Per the user's direction, each origin repo has a different job and the suite is standalone.

### D8. Script preparation calls any OpenAI-compatible endpoint

The transport is chat completions configured by a base URL, an API key and a model name, read from configuration or environment at call time. Each call sends the stage's JSON Schema as the response format, validates the reply against the same schema model, and on a rejected request or invalid output retries a bounded number of times with the validation errors appended. Persistent failure ends the run with a reason and no partial script.

- **Why:** It is the one interface every major provider and local runner exposes, and it removes the Vertex dependency.
- **No tool calling:** the agents need none (D2), so the suite does not depend on the least portable part of the contract.
- **Alternative rejected:** Plain-text JSON prompting without a schema. Harder to validate, and output varies more between endpoints.

### D9. A Gemini configuration keeps the existing filter settings

When script preparation is pointed at Gemini, the transport switches to Google's own SDK and sends the existing setting of every harm category to off. Every other endpoint uses D8 unchanged. The Gemini speech clients are not affected: they send no settings today and keep doing so.

- **Why:** "Any OpenAI-compatible endpoint" and "keep the Gemini filter settings" can only both hold this way, because the compatibility surface does not accept the settings for chat.
- **Trade-off:** One extra transport, living in the same extra that already provides the Gemini speech client.

### D10. Packaging and tooling follow the Python repository rules

`uv init --package` src layout; `.python-version` pinned to the latest supported Python; ruff with 120-column lines, the reference rule set, Google-style docstrings and absolute imports; `ty`; pytest with branch coverage failing under 80% and hermetic tests; `uv run` pre-commit hooks; GitHub Actions CI with quality and test jobs plus an ffmpeg install step; Conventional Commits; no direct pushes to the default branch; `CHANGELOG.md`; and a generated `AGENTS.md` carrying the rules. ffmpeg and ffprobe are external binaries. Provider extras (OpenAI-compatible transport, Gemini, Cartesia, Edge) replace the planned agents extra.

- **Why:** The rules are the user's standard for Python repositories, and CI must install ffmpeg because mastering, QC and video shell out to it.

### D11. The change is tracked in the new repository

The specs describe the suite, and this worktree's OpenSpec scope is `listenuplads` only. Scaffolding gives `story-production-suite` its own OpenSpec root and this change moves there before any porting work; the origin removals are tasks in that copy.

- **Why:** Archiving the change here would write the suite's specs into the web app's repository.

### D12. A source path is deleted only after its replacement is pushed

Removal is gated: the ported code is on the suite's default branch in a tagged release, and the origin repository's own suite passes without the deleted paths. Each origin repository gets one pull request, merged only after its own CI is green.

## Source removal

| Repository | Deleted | Edited | Kept |
|---|---|---|---|
| `listenuplads` | `pipeline/` (code, casting matrix, rubric, TTS strategy document), `tests/test_audio_pipeline.py` | Header comment in `src/catalog.ts` that points at the pipeline's summary file; the `pipeline/artifacts/` ignore rule | Web app, catalog, tests |
| `story-builder` | `src/storybuilder/agents/`, `src/storybuilder/genai/`, `tests/agents/`, `tests/genai/`, `main.py` (it only launches the TTS client) | `src/storybuilder/__init__.py`; `pyproject.toml` (`genai-tts` script and dependencies only the removed code used); Gemini client fakes used only by the removed suites in `tests/conftest.py`, `tests/helpers_external_fakes.py`, `tests/misc/test_keys.py`; README, AGENTS, CHANGELOG | Downloader, dashboard, analysis, `db_tools`, stories |
| `story-analysis` | `pipeline/micro_drama/`, `types/pipeline/micro_drama/`, `tests/test_micro_drama.py`, `tests/test_micro_drama_seams.py`, `tests/test_audio_validation.py`, `samples/micro_drama_casts.json`, `docs/plans/micro-drama-extraction.md` | `tests/test_env.py` (one test imports the Gemini engine); mentions in `pipeline/env.py` and `docs/ARCHITECTURE.md`; dependencies only the removed code used | Scraper pipeline, insights, ranking (`tts_prioritizer`), audition (`tts_audition`) |

The casting matrix, the editorial rubric and the TTS strategy document move into the suite before `listenuplads/pipeline/` is deleted.

## Risks / Trade-offs

- [Endpoints differ in structured-output quality] → Schema validation with bounded retry; failure names the fields; a prepared script remains an alternative input.
- [`split_prompts.py` is missing from `story-builder`] → Rebuild it from `tests/genai/test_split_prompts.py`, which documents the expected behaviour, and record that origin in the module docstring.
- [Extracting the agents drops Vertex session and memory services] → Both sub-agents were single-turn, so nothing depended on sessions. Gemini speech session continuity (the 2-minute TTL) becomes the engine's responsibility, with retry on expiry and exponential backoff on 429 on the same credential.
- [Fonts are hardcoded system paths; captions name "DejaVu Sans"] → Fonts bundled with their licence; a missing font file fails the render naming the file.
- [Deleting from origin repos breaks references that remain] → The table above lists every reference found; each removal PR is verified by a reference scan plus that repository's own suite.
- [Three test suites, two runners] → Ported suites run under pytest in the suite with hermetic fixtures. Origin suites stay as they are.
- [Behavior drift during reconciliation] → Each stage gets characterization tests built from its source's passing tests before the source path is rewritten.

## Migration Plan

1. Scaffold `jgf-dev/story-production-suite` with CI and its OpenSpec root; move this change there.
2. Port with characterization tests: models and engine protocol, mastering and QC, timing/captions/video, chunking, then the two prompt packs and their transports.
3. Reconcile onto one model (D1), remove superseded paths inside the suite only, and tag a release.
4. Remove from each origin repository in one pull request, only after step 3 is pushed (D12).

Rollback: before step 4 no origin repository has changed. After step 4, revert that repository's removal PR; the suite does not depend on any origin repository.

## Open Questions

- Default endpoint and model for script preparation (provisional: none, configured per run). Safe to set later.
