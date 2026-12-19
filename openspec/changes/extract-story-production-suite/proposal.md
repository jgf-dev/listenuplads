# Proposal

## Why

Producing a narrated story or a captioned video currently draws on tools spread across three repositories with different primary jobs, and the three copies of the audio code have drifted apart. A standalone suite lets a producer start with story text and deliver finished media without installing a web app, scraper, or analysis project, and gives that code one home.

## What Changes

- Create `story-production-suite`: an independently installable Python library and CLI in its own repository, reconciling the overlapping synthesis, casting and audio processing from the three sources into one pipeline.
- Extract the TTS script-writing agents from `story-builder` (the Gemini story analyzer and scene writer, and the Cartesia prompt pack) and run them against any OpenAI-compatible endpoint. A Gemini-specific configuration keeps the existing all-off content-filter settings. Accept an already prepared script as an alternative to running the agents.
- Carry the Gemini speech clients over as they are: they send no content-filter settings today, and that does not change.
- Combine `listenuplads` mastering and QC with `story-analysis` dialogue timing, captions and video composition. Export finished audio on its own or render a video from the same production.
- Deliver ordinary files the operator copies wherever needed. No origin repository installs the package or changes its application.
- Once the ported code is committed and pushed in the new repository, delete it from the three origin repositories, one pull request per repository. **BREAKING** for anyone running the removed `listenuplads/pipeline/` scripts, the `story-builder` `genai-tts` entry point and `tts_prompt_crafter` agents, or the `story-analysis` `pipeline/micro_drama` module.

## Capabilities

### New Capabilities
- `story-audio-production`: prepare a TTS script, synthesize it, and export a mastered story with a quality report.
- `story-video-composition`: render a captioned story video from prepared production assets independently of audio generation.

### Modified Capabilities

## Impact

Sources: `listenuplads/pipeline/`, `story-builder/src/storybuilder/{agents,genai}/`, and `story-analysis/pipeline/micro_drama/`. The new repository owns the extracted code, its resources, and production tests, and this change is tracked there once the repository exists. What each origin repository loses and keeps is listed under "Source removal" in design.md; each origin repository's own test suite is the regression gate. Provider credentials and media tools are dependencies of the relevant production stages, not of the three origin applications.
