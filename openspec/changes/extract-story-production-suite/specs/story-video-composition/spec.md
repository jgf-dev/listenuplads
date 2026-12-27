# Spec Delta

## Purpose

Renders a captioned story video from a script and mastered audio, so the same production can ship as video or as audio alone.

## ADDED Requirements

### Requirement: Video rendering from production assets
The suite SHALL render a video from a script and a matching mastered audio file, with or without a prior audio run inside the suite.

#### Scenario: Audio was produced by the suite
- **WHEN** the operator renders video for a run that produced audio and a script
- **THEN** a video file with the full audio duration is written to the run directory

#### Scenario: Audio is supplied from outside
- **WHEN** the operator supplies a script and an audio file that were not produced by the suite
- **THEN** a video file is rendered from those assets

### Requirement: Captioned subtitles
The suite SHALL burn timed captions into the video and SHALL also write them as standalone subtitle files.

#### Scenario: Captions are enabled
- **WHEN** video is rendered with captions enabled
- **THEN** the video shows speaker-timed captions and subtitle files are written alongside it

#### Scenario: Captions are disabled
- **WHEN** video is rendered with captions disabled
- **THEN** the video contains no captions and no subtitle files are written

### Requirement: Caption timing follows the audio
The suite SHALL derive caption timing from the rendered audio so that each caption appears while its line is spoken.

#### Scenario: A line starts mid-file
- **WHEN** a dialogue line begins several seconds into the audio
- **THEN** its caption appears at that point and remains until the line ends

### Requirement: Visual styling
The suite SHALL apply the configured caption style, fonts and branding, and SHALL fail clearly when a required visual asset is missing.

#### Scenario: Style is configured
- **WHEN** caption style and branding are configured for a render
- **THEN** the rendered video uses that style and branding

#### Scenario: Font is missing
- **WHEN** a configured font file is not available at render time
- **THEN** the run stops with an error naming the missing file

### Requirement: Video quality check
The suite SHALL verify that the rendered file is a playable video whose duration matches the audio within a small tolerance.

#### Scenario: Render is valid
- **WHEN** rendering completes normally
- **THEN** the output is reported as valid with its duration and file size

#### Scenario: Output is unreadable
- **WHEN** the rendered file cannot be read as a video stream
- **THEN** the run reports the render as failed and does not list the file as a deliverable
