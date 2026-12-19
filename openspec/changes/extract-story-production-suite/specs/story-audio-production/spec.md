# Spec Delta

## Purpose

Turns story text or a prepared script into finished, quality-checked story audio that can be copied to any player or downstream system.

## ADDED Requirements

### Requirement: Script preparation from story text
The suite SHALL turn source story text into a structured TTS script containing speaker-attributed narration and dialogue with scene, character and intimacy metadata.

#### Scenario: Story text is provided
- **WHEN** the operator supplies story text for preparation
- **THEN** a structured script with scenes, characters and speaker-attributed lines is produced and saved

#### Scenario: Preparation fails
- **WHEN** the text cannot be converted into a valid script
- **THEN** the run reports the failure with a reason and no partial script is presented as complete

### Requirement: Prompt packs
The suite SHALL offer a choice of script preparation prompt packs, each tuned for a different speech engine family, and SHALL reject an unknown pack before sending any request.

#### Scenario: A pack is chosen
- **WHEN** the operator names a supported prompt pack
- **THEN** preparation runs that pack's prompt sequence

#### Scenario: An unknown pack is named
- **WHEN** the operator names a prompt pack that does not exist
- **THEN** the run stops before any request is sent and names the pack

### Requirement: Script preparation endpoint
The suite SHALL run script preparation against any OpenAI-compatible endpoint specified by a base URL, an API key and a model name.

#### Scenario: Custom endpoint is configured
- **WHEN** the operator configures a base URL, an API key and a model for script preparation
- **THEN** preparation requests are sent to that endpoint

#### Scenario: Endpoint returns output that does not match the schema
- **WHEN** the endpoint returns a reply that does not satisfy the script schema
- **THEN** the suite retries with the validation errors and, if the reply still does not satisfy the schema, fails naming the invalid fields without producing a script

### Requirement: Gemini content-filter settings for script preparation
The suite SHALL keep the existing content-filter settings when script preparation runs on Gemini: every harm category set to off.

#### Scenario: Preparation runs on Gemini
- **WHEN** script preparation is configured for Gemini
- **THEN** each request carries the setting that turns every harm category off

#### Scenario: Preparation runs on another endpoint
- **WHEN** script preparation is configured for a non-Gemini endpoint
- **THEN** requests carry no Gemini-specific settings

### Requirement: Prepared script input
The suite SHALL accept an already prepared script as production input, skipping text preparation entirely.

#### Scenario: Prepared script is supplied
- **WHEN** the operator supplies a valid prepared script
- **THEN** synthesis starts from that script without invoking the text preparation stage

#### Scenario: Script is invalid
- **WHEN** a supplied script does not satisfy the expected structure
- **THEN** the run stops before synthesis and reports which parts of the script are invalid

### Requirement: Speech synthesis
The suite SHALL synthesize each script line with the voice assigned to its speaker and SHALL support more than one speech provider.

#### Scenario: Lines are rendered per speaker
- **WHEN** a script contains lines from two different speakers
- **THEN** each line is rendered with the voice assigned to its speaker

#### Scenario: Provider is selected explicitly
- **WHEN** the operator names a supported speech provider for a run
- **THEN** that provider is used, or the run reports that the provider is unavailable

#### Scenario: Synthesis fails mid-run
- **WHEN** a line cannot be synthesized after the configured retries
- **THEN** the run fails with the offending line identified and no finished master is exported

### Requirement: Gemini speech requests carry no content-filter settings
The suite SHALL send Gemini speech synthesis requests without content-filter settings, as the current clients do.

#### Scenario: Speech is synthesized with Gemini
- **WHEN** a line is synthesized with the Gemini engine
- **THEN** the request contains no content-filter settings

### Requirement: Voice and casting configuration
The suite SHALL let the operator assign voices to characters through a casting configuration, and SHALL apply a configured default when a character has no assignment.

#### Scenario: Character has an assignment
- **WHEN** the casting configuration assigns a voice to a character
- **THEN** lines for that character are synthesized with the assigned voice

#### Scenario: Character has no assignment
- **WHEN** a character has no voice assignment
- **THEN** the configured default voice is used and the run records that the default was applied

### Requirement: Audio mastering
The suite SHALL assemble synthesized lines into one continuous master that meets configured loudness, true-peak and pause-length targets.

#### Scenario: Master is produced
- **WHEN** synthesis completes for every line
- **THEN** a single mastered audio file is written at the configured export format

#### Scenario: Raw parts are uneven
- **WHEN** the loudness of individual parts differs before mastering
- **THEN** the mastered file still measures within the configured loudness tolerance

### Requirement: Quality report
The suite SHALL measure the mastered file and write a quality report next to it stating whether it passed and listing every failed target.

#### Scenario: Master passes all targets
- **WHEN** the mastered file meets every configured target
- **THEN** the report records a pass with the measured loudness, true peak and pause metrics

#### Scenario: Master fails a target
- **WHEN** the mastered file misses one or more targets
- **THEN** the report records a fail and names each missed target with its measured value

### Requirement: Optional sound design
The suite SHALL allow ambience, music and sound effects to be layered under the voice, and SHALL produce clean narration when none are supplied.

#### Scenario: No sound design is supplied
- **WHEN** a run has no ambience, music or effect tracks
- **THEN** the exported master contains voice only

#### Scenario: Sound design is supplied
- **WHEN** ambience or music is supplied for a scene
- **THEN** it is mixed beneath the voice in the exported master and the mix is included in the quality measurement

### Requirement: Exported deliverables
The suite SHALL write its outputs as ordinary files in a run directory: the mastered audio, the quality report, and the script that was produced.

#### Scenario: Run completes
- **WHEN** a run finishes
- **THEN** the run directory contains the mastered audio file, a machine-readable quality report and the script used or produced

#### Scenario: Outputs are consumed elsewhere
- **WHEN** finished files are copied to another system
- **THEN** they play and parse without the suite installed

#### Scenario: Script is read by existing tools
- **WHEN** the exported script is opened by a tool built on the existing script JSON shape
- **THEN** it parses without conversion
