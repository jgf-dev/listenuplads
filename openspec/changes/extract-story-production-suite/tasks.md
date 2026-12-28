# Tasks

## 1. Scaffold

- [ ] 1.1 Create `jgf-dev/story-production-suite` with `uv init --package` (src layout), a pinned `.python-version`, and a console script entry point; verify `uv run story-production-suite --help` prints usage and the repository exists on its default branch
- [ ] 1.2 Add the tooling the Python rules require: ruff (120-column lines, the reference rule set, Google-style docstrings, absolute imports), `ty`, pytest with branch coverage failing under 80%, `uv run` pre-commit hooks, `.github/workflows/ci.yml` with quality and test jobs plus an ffmpeg install step, `CHANGELOG.md`, and a generated `AGENTS.md` carrying the rules; verify the first pull request's CI is green and `uv run pre-commit run --all-files` passes
- [ ] 1.3 Add runtime dependencies and provider extras (OpenAI-compatible transport, Gemini, Cartesia, Edge), documenting ffmpeg and ffprobe as external binaries; verify `uv sync --all-extras` succeeds and importing every extra's module reads no credentials and opens no connection
- [ ] 1.4 Initialize OpenSpec in the new repository, move the `extract-story-production-suite` artifacts into it, and delete this worktree's copy of the change once the move is confirmed; verify `openspec status --change extract-story-production-suite` reports 4/4 artifacts in the new repository and `openspec validate extract-story-production-suite --strict` passes there

## 2. Production model and engine protocol

- [ ] 2.1 Port `story-analysis`'s `TTSEngine` protocol, `VoiceProfile`, `ROLES`, `DialogueLine`, `SubtitleCue`, `AudioClip`, `ComposedAudio` into the suite namespace; verify ported type tests pass unchanged
- [ ] 2.2 Define the unified `Production`, `Script`, `Scene`, `Line`, `Character` models and converters from `listenuplads` `SceneSpec` JSON and `story-analysis` `MicroDramaScript` JSON; verify round-trip tests preserve speaker, timing, and intimacy metadata and the exported JSON matches the existing `MicroDramaScript.to_dict()` shape
- [ ] 2.3 Implement `JsonScriptPreparer` with schema validation; verify a valid script loads without calling any agent, and an invalid script reports the offending fields and stops before synthesis

## 3. Speech synthesis

- [ ] 3.1 Port the Edge TTS engine and `_audio` helpers (format conversion, duration probe) from `story-analysis`; verify ported synthesis tests pass with a recorded fixture
- [ ] 3.2 Port and merge the Gemini TTS clients from all three sources into one engine that sends no content-filter settings, with retry on session expiry and exponential backoff on 429 on the same credential; verify a multi-speaker chunk synthesizes, the request body carries no safety settings, session expiry triggers the retry, and a 429 backs off without switching credentials
- [ ] 3.3 Rebuild `split_prompts.py` from `story-builder`'s `tests/genai/test_split_prompts.py` (the original is not in the tracked tree) and port the prompt schema assembly; verify the ported split cases pass and the module docstring records the rebuilt origin
- [ ] 3.4 Port Fish Audio and Cartesia clients as engines; verify each synthesizes against a mocked HTTP response and fails clearly when its API key is absent
- [ ] 3.5 Implement provider selection by name and the casting-matrix voice assignment with a configured default; verify an assigned voice is used, an unassigned character gets the default and the run records it, and an unknown provider name is rejected

## 4. Mastering and quality control

- [ ] 4.1 Port `mastering.py` (dual-pass EBU R128, stitch, ambience/SFX ducked mixing) and `qc_harness.py` (`ProductionTarget`, ebur128, silence, drift, read-rate) from `listenuplads`; verify ported `test_audio_pipeline` cases pass
- [ ] 4.2 Feed per-line clip timings into the stitcher so measured pauses reflect real boundaries; verify a synthetic 6 dB part-to-part swing masters within tolerance and an over-long gap is reported
- [ ] 4.3 Write the machine-readable quality report next to the master; verify a passing master records pass with metrics and a failing one names each missed target with its value

## 5. Script preparation

- [ ] 5.1 Port the story-analyzer and scene-writer prompts and schema models from `story-builder` as the `gemini-tts` prompt pack; verify the ported `test_prompts` cases pass under pytest
- [ ] 5.2 Port the Cartesia prompt pack (markdown parser → emotion analyzer → prompt formatter) from the YAML agents; verify each stage's output matches a recorded fixture and an unknown pack name is rejected before any request
- [ ] 5.3 Implement the OpenAI-compatible transport (base URL, API key, model; JSON Schema response format; validation with bounded retry); verify against a local fake endpoint that valid output passes, invalid output is retried with the validation errors, and persistent invalidity fails naming the fields with no script written
- [ ] 5.4 Add the Gemini configuration on Google's SDK with every harm category off; verify its requests carry those settings and non-Gemini endpoints send none
- [ ] 5.5 Wire the packs as the script-preparation stage with the root agent's tools replaced by deterministic code (story read from the CLI input, scene files written as the exported script, splitting left to synthesis); verify story text produces a valid script through the fake endpoint and a failed stage leaves no partial script

## 6. Video composition

- [ ] 6.1 Port `CaptionStyler` (ASS/SRT) and `VideoCompositor` from `story-analysis`; move casts, social handles and brand text into package data and bundle DejaVu with its licence in place of the hardcoded system paths; verify caption timing tests pass, the imported casts file is read from package data, and a missing font file fails naming the file
- [ ] 6.2 Port the FFmpeg renderer as a `VideoStage` that accepts a script file and an external audio file; verify a video renders with captions on, none are produced with captions off, and the duration check flags a mismatched audio file

## 7. CLI and deliverables

- [ ] 7.1 Implement CLI commands for prepare, synthesize, master, video, and an all-in-one run over either story text or a prepared script, with options for the prompt pack and the script-preparation endpoint; verify each command runs against a fixture and the run directory contains master, quality report, and script
- [ ] 7.2 Add the README covering install, extras, provider credentials, the endpoint options, and the file handoff; verify every documented command runs as written

## 8. Integration and release

- [ ] 8.1 Run an end-to-end fixture (story text → video) and an audio-only run from a prepared script through the installed package; verify all deliverables and the quality report pass
- [ ] 8.2 Run the full quality gate locally (ruff, `ty`, pytest with coverage at or above 80%) and confirm CI is green on the default branch; verify coverage meets the threshold in both
- [ ] 8.3 Tag a release and push it; verify the tag exists on the default branch and includes every ported path, since this is the gate for group 9

## 9. Source removal (only after 8.3)

- [ ] 9.1 `listenuplads`: move the casting matrix, the editorial rubric and the TTS strategy document into the suite, then delete `pipeline/` and `tests/test_audio_pipeline.py`, repoint the header comment in `src/catalog.ts` that references the pipeline's summary file, and drop the `pipeline/artifacts/` ignore rule; verify `vp run build`, `vp test`, and `node --test tests/test_trust_surfaces.test.mjs` pass
- [ ] 9.2 `story-builder`: delete `src/storybuilder/agents/`, `src/storybuilder/genai/`, `tests/agents/`, `tests/genai/`, and `main.py`; drop `agents` and `genai` from `src/storybuilder/__init__.py`, the `genai-tts` script and the dependencies only the removed code used from `pyproject.toml`; prune the Gemini client fakes used only by the removed suites in `tests/conftest.py`, `tests/helpers_external_fakes.py`, and `tests/misc/test_keys.py`; update README, AGENTS, and CHANGELOG; verify the remaining suite passes and a search for the removed module names finds nothing outside the changelog
- [ ] 9.3 `story-analysis`: delete `pipeline/micro_drama/`, `types/pipeline/micro_drama/`, `tests/test_micro_drama.py`, `tests/test_micro_drama_seams.py`, `tests/test_audio_validation.py`, `samples/micro_drama_casts.json`, and `docs/plans/micro-drama-extraction.md`; remove the Gemini-engine test from `tests/test_env.py`, the mentions in `pipeline/env.py` and `docs/ARCHITECTURE.md`, and the dependencies only the removed code used; verify the remaining suite passes and a search for `micro_drama` finds nothing outside the changelog and sample story ids
- [ ] 9.4 Open one pull request per origin repository linking the suite release tag and merge each only after its own CI is green; verify each repository's default branch passes its suite after merge
