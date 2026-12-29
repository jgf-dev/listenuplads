#!/usr/bin/env python3
"""Comprehensive Unit & Verification Tests for Audio Production Pipeline.

Tests:
- Quality Control (QC) Harness & Metric Calculation
- EBU R128 Mastering & Dynamic Sidechain Ducking
- OpenRouter Client Configuration & Canonical Prompt Generation
- Fish Audio Client Configuration & Model Options
- Casting Matrix Structure & Archetype Voice Mappings
- Pipeline Orchestration & 2-Voice Transcript Splitting
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

# Ensure pipeline modules are importable
REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

from qc_harness import AudioQCHarness
from mastering import (
    generate_synthetic_sfx,
    layer_ambience_bed,
    master_single_track,
    mix_soundtrack_and_sfx,
    stitch_parts,
)
from openrouter_client import OpenRouterClient
from fish_audio_client import FishAudioClient
from gemini_tts_client import GeminiTTSClient
from local_neural_tts import (
    LocalTTSUnavailableError,
    extract_clean_spoken_text,
    has_local_tts_engine,
    parse_dialogue_turns,
)
from tts_orchestrator import AudioPipelineOrchestrator, SceneSpec

HAS_FFMPEG = shutil.which("ffmpeg") is not None
HAS_LOCAL_TTS = has_local_tts_engine()


class TestAudioPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.work_dir = pathlib.Path(cls.temp_dir.name)
        cls.sample_wav = ""
        cls.ambience_wav = ""

        if not HAS_FFMPEG:
            return

        # Generate a 6-second test WAV file with speech-like modulation using ffmpeg
        cls.sample_wav = str(cls.work_dir / "sample_speech.wav")
        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=6.0",
            "-af",
            "volume=-18dB,tremolo=f=1.5:d=0.3",
            "-ar",
            "24000",
            "-ac",
            "1",
            cls.sample_wav,
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        # Generate a background ambience bed
        cls.ambience_wav = str(cls.work_dir / "room_ambience.wav")
        cmd_amb = [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anoisesrc=d=5.0:c=pink:r=24000:a=0.05",
            "-af",
            "volume=-25dB",
            cls.ambience_wav,
        ]
        subprocess.run(cmd_amb, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_qc_harness_probe_and_analysis(self):
        harness = AudioQCHarness()
        duration, channels, rate = harness.probe_format(self.sample_wav)
        self.assertAlmostEqual(duration, 6.0, delta=0.2)
        self.assertEqual(channels, 1)
        self.assertEqual(rate, 24000)

        metrics = harness.run_ebur128_analysis(self.sample_wav)
        self.assertIn("integrated_lufs", metrics)
        self.assertIn("true_peak_dbfs", metrics)
        self.assertIn("loudness_range_lu", metrics)

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_mastering_and_qc_pass(self):
        mastered_wav = str(self.work_dir / "mastered_sample.wav")
        master_single_track(self.sample_wav, mastered_wav, target_lufs=-16.0, true_peak_dbtp=-1.0)
        self.assertTrue(os.path.exists(mastered_wav))

        harness = AudioQCHarness()
        res = harness.evaluate_file(mastered_wav)
        self.assertAlmostEqual(res.integrated_lufs, -16.0, delta=1.5)
        self.assertLessEqual(res.true_peak_dbfs, -0.9)
        self.assertTrue(res.passed_qc)

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_stitch_parts(self):
        part1 = str(self.work_dir / "part1.wav")
        part2 = str(self.work_dir / "part2.wav")
        for p in (part1, part2):
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=300:d=1.5", "-ar", "24000", "-ac", "1", p],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        stitched_wav = str(self.work_dir / "stitched.wav")
        stitch_parts([part1, part2], stitched_wav, gap_duration_sec=0.4)
        self.assertTrue(os.path.exists(stitched_wav))

        harness = AudioQCHarness()
        dur, _, _ = harness.probe_format(stitched_wav)
        self.assertGreater(dur, 2.8)

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_layer_ambience_bed(self):
        mixed_wav = str(self.work_dir / "mixed_layered.wav")
        layer_ambience_bed(self.sample_wav, self.ambience_wav, mixed_wav, duck_amount_db=-14.0)
        self.assertTrue(os.path.exists(mixed_wav))

        harness = AudioQCHarness()
        res = harness.evaluate_file(mixed_wav)
        self.assertTrue(res.passed_qc)

    def test_openrouter_client_init(self):
        client = OpenRouterClient(api_key="test-key", default_model="google/gemini-2.5-flash")
        self.assertEqual(client.default_model, "google/gemini-2.5-flash")
        self.assertEqual(client.base_url, "https://openrouter.ai/api/v1")

    def test_fish_audio_client_init(self):
        client = FishAudioClient(api_key="test-fish-key", default_model="s2.1-pro-free")
        self.assertEqual(client.default_model, "s2.1-pro-free")
        self.assertEqual(client.base_url, "https://api.fish.audio/v1")

    def test_casting_matrix_has_all_archetypes_and_providers(self):
        matrix_path = REPO_ROOT / "pipeline" / "casting_matrix.json"
        self.assertTrue(matrix_path.exists())
        with open(matrix_path, "r") as f:
            data = json.load(f)

        archetypes = data.get("archetypes", [])
        self.assertGreaterEqual(len(archetypes), 5)

        for arch in archetypes:
            voices = arch.get("voices", {})
            self.assertIn("gemini", voices)
            self.assertIn("fish_audio", voices)
            self.assertIn("chatterbox", voices)
            self.assertIn("orpheus_3b", voices)

    def test_transcript_splitting_limit_2_voices(self):
        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_out"))
        multi_speaker_transcript = """
Narrator: The locker room was quiet after practice.
Marcus: You played great today, Julian.
Julian: Thanks, Marcus. You weren't bad yourself.
Coach: Good hustle, both of you. Hit the showers.
Marcus: See you tomorrow, Coach.
Julian: Goodnight, sir.
"""
        chunks = orchestrator.split_transcript_by_speakers(multi_speaker_transcript, max_speakers=2)
        # Should split when Coach enters (3rd speaker)
        self.assertGreaterEqual(len(chunks), 2)
        for chunk in chunks:
            lines = [l for l in chunk.split("\n") if ":" in l]
            speakers = {l.split(":", 1)[0].strip() for l in lines}
            self.assertLessEqual(len(speakers), 2)

    @unittest.skipUnless(HAS_FFMPEG and HAS_LOCAL_TTS, "Requires ffmpeg and a local TTS engine")
    def test_orchestrator_scene_processing(self):
        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_out"))
        scene = SceneSpec(
            scene_id="scene_test_001",
            title="Late Night Study",
            setting="A quiet dorm room late at night.",
            intimacy_level="medium",
            characters={
                "Julian": {"voice": "Enceladus", "profile": "Soft and thoughtful"},
                "Marcus": {"voice": "Algenib", "profile": "Warm and protective"},
            },
            transcript="Julian: Hey Marcus, did you finish the assignment?\nMarcus: Just wrapping it up now.",
            ambience_path=self.ambience_wav,
        )
        result = orchestrator.process_scene(scene)
        self.assertEqual(result.scene_id, "scene_test_001")
        self.assertTrue(os.path.exists(result.stitched_master_wav))
        self.assertTrue(os.path.exists(result.final_layered_wav))
        self.assertTrue(result.passed_qc)

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_orchestrator_scene_processing_mocked_local_tts(self):
        def _fake_local_tts(_prompt, output_wav, speed=0.94, prefer_fast=False):
            os.makedirs(os.path.dirname(output_wav), exist_ok=True)
            shutil.copy2(self.sample_wav, output_wav)
            return output_wav

        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_mock"))
        orchestrator.fish_audio.api_key = ""
        orchestrator.gemini_tts._client = None
        scene = SceneSpec(
            scene_id="scene_mock_001",
            title="Late Night Study",
            setting="A quiet dorm room late at night.",
            intimacy_level="medium",
            characters={
                "Julian": {"voice": "Enceladus", "profile": "Soft and thoughtful"},
                "Marcus": {"voice": "Algenib", "profile": "Warm and protective"},
            },
            transcript="Julian: Hey Marcus, did you finish the assignment?\nMarcus: Just wrapping it up now.",
            ambience_path=self.ambience_wav,
        )
        with patch("local_neural_tts.synthesize_speech_local", side_effect=_fake_local_tts):
            result = orchestrator.process_scene(scene)
        self.assertEqual(result.scene_id, "scene_mock_001")
        self.assertTrue(os.path.exists(result.stitched_master_wav))
        self.assertTrue(os.path.exists(result.final_layered_wav))
        self.assertTrue(result.passed_qc)

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_soundtrack_and_sfx_mixing(self):
        sfx_wav = str(self.work_dir / "test_thud.wav")
        generate_synthetic_sfx(sfx_wav, sfx_type="thud")
        self.assertTrue(os.path.exists(sfx_wav))

        mixed_out = str(self.work_dir / "mixed_sfx_soundtrack.wav")
        mix_soundtrack_and_sfx(
            dialogue_wav=self.sample_wav,
            output_wav=mixed_out,
            ambience_wav=self.ambience_wav,
            spot_sfx_list=[{"path": sfx_wav, "time_sec": 1.0, "gain_db": -6.0}],
        )
        self.assertTrue(os.path.exists(mixed_out))
        harness = AudioQCHarness()
        qc = harness.evaluate_file(mixed_out)
        self.assertTrue(qc.passed_qc)

    @unittest.skipUnless(HAS_FFMPEG and HAS_LOCAL_TTS, "Requires ffmpeg and a local TTS engine")
    def test_gender_casting_policy_auto_remapping(self):
        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_out"))
        scene = SceneSpec(
            scene_id="scene_gender_test",
            title="Male Character Remap Test",
            setting="Locker room",
            intimacy_level="none",
            characters={
                "Narrator": {"voice": "Kore", "profile": "Erroneously assigned female voice"},
            },
            transcript="Narrator: Testing male voice enforcement.",
        )
        result = orchestrator.process_scene(scene)
        self.assertEqual(result.scene_id, "scene_gender_test")
        # Character voice should have been remapped away from Kore to default male fallback
        self.assertEqual(scene.characters["Narrator"]["voice"], "Zubenelgenubi")

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_gender_casting_policy_auto_remapping_mocked(self):
        def _fake_local_tts(_prompt, output_wav, speed=0.94, prefer_fast=False):
            os.makedirs(os.path.dirname(output_wav), exist_ok=True)
            shutil.copy2(self.sample_wav, output_wav)
            return output_wav

        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_gender_mock"))
        orchestrator.fish_audio.api_key = ""
        orchestrator.gemini_tts._client = None
        scene = SceneSpec(
            scene_id="scene_gender_mock",
            title="Male Character Remap Test",
            setting="Locker room",
            intimacy_level="none",
            characters={
                "Narrator": {"voice": "Kore", "profile": "Erroneously assigned female voice"},
            },
            transcript="Narrator: Testing male voice enforcement.",
        )
        with patch("local_neural_tts.synthesize_speech_local", side_effect=_fake_local_tts):
            result = orchestrator.process_scene(scene)
        self.assertEqual(result.scene_id, "scene_gender_mock")
        self.assertEqual(scene.characters["Narrator"]["voice"], "Zubenelgenubi")

    @unittest.skipUnless(HAS_FFMPEG, "Requires ffmpeg")
    def test_spectral_balance_and_timbre_drift(self):
        harness = AudioQCHarness()
        low, high, balance = harness.measure_spectral_balance(self.sample_wav)
        self.assertIsInstance(balance, float)
        # Running series check on identical file should have 0 drift
        results, issues = harness.evaluate_scene_series([self.sample_wav, self.sample_wav])
        self.assertEqual(len(issues), 0)

    def test_gemini_tts_client_speaker_parsing_and_remapping(self):
        client = GeminiTTSClient()
        prompt = """# SYSTEM PREAMBLE: Synthesize speech ONLY for the transcripts under the #### TRANSCRIPT headers.
# AUDIO PROFILE: Test Remap
### DIRECTOR'S NOTES
- Narrator (Voice: Kore)
- Partner (Voice: Algenib)
#### TRANSCRIPT
[Narrator]
Narrator: [sighs] Intimate moment.
Partner: [whispers] Right here.
"""
        sp_to_vc, active = client.parse_speakers_from_markdown(prompt)
        self.assertIn("Narrator", active)
        self.assertIn("Partner", active)

        speech_config = client.build_speech_config(active, sp_to_vc)
        # Google GenAI requires exactly 2 speaker voice configs
        self.assertEqual(len(speech_config), 2)
        # Feminine voice 'Kore' must be remapped to male fallback
        self.assertNotEqual(speech_config[0]["voice"], "Kore")
        self.assertEqual(speech_config[0]["voice"], "Zubenelgenubi")
        self.assertEqual(speech_config[1]["voice"], "Algenib")

    def test_gemini_tts_speech_config_multi_speaker_constraint(self):
        client = GeminiTTSClient()
        # Single active speaker test
        speech_config = client.build_speech_config(["SoloProtagonist"], {"SoloProtagonist": "Algenib"})
        self.assertEqual(len(speech_config), 2)
        self.assertEqual(speech_config[0]["speaker"], "SoloProtagonist")
        self.assertEqual(speech_config[0]["voice"], "Algenib")
        self.assertEqual(speech_config[1]["speaker"], "DummySecondary")
        self.assertEqual(speech_config[1]["voice"], "Puck")

    def test_local_neural_tts_strips_director_notes_and_headers(self):
        prompt = """# SYSTEM PREAMBLE: Synthesize speech ONLY for the transcripts under the #### TRANSCRIPT headers. Do NOT read aloud the section titles, scene descriptions, actor names, or director notes.
# AUDIO PROFILE: Levi & Ewan
## "The Bedroom Hold"
### THE SCENE: Dim cabin bedroom at morning.
### DIRECTOR'S NOTES
Style:
- Ewan (Voice: Algenib): Heavy physical mass, deep low pitch floor, chest resonance.
- Levi (Voice: Puck): Equal adult male pinned beneath Ewan.
Pace: Deliberate, rhythmic, physical pacing.
Accent: Standard American
#### TRANSCRIPT
Narrator: He was in me to the root, and I took it.
Ewan: [low, voiced] "Don't fucking move, Levi. I'm close."
"""
        speakers, turns = parse_dialogue_turns(prompt)
        self.assertEqual(set(speakers.keys()), {"Narrator", "Ewan"})
        self.assertEqual(len(turns), 2)
        spoken = extract_clean_spoken_text(prompt)
        for forbidden in (
            "SYSTEM PREAMBLE",
            "DIRECTOR'S NOTES",
            "Style",
            "Pace",
            "Accent",
            "Standard American",
            "Algenib",
            "Heavy physical mass",
            "low, voiced",
            "headers",
        ):
            self.assertNotIn(forbidden, spoken)

    def test_local_neural_tts_avoids_narrator_puck_collision(self):
        prompt = """# AUDIO PROFILE: Sterling & Devon
### DIRECTOR'S NOTES
- Sterling (Voice: Alnilam): Sharp, authoritative executive baritone.
- Devon (Voice: Puck): Composed rival, equal footing.
#### TRANSCRIPT
Narrator: Only the city skyline lit the glass table between us.
Sterling: [low, voiced] "You fought me on every clause, Devon."
Devon: [tight] "And you yielded on the last two."
"""
        speakers, _ = parse_dialogue_turns(prompt)
        self.assertEqual(speakers["Sterling"], "am_michael")
        self.assertEqual(speakers["Devon"], "am_puck")
        self.assertNotEqual(speakers["Narrator"], speakers["Devon"])
        self.assertEqual(len(set(speakers.values())), 3)

    def test_local_neural_tts_matches_titled_speakers(self):
        prompt = """# AUDIO PROFILE: Officer Miller & Dr. Bennett
### DIRECTOR'S NOTES
Style:
- Officer Miller (Voice: Algenib): Uniformed patrol officer, deep teasing tone.
- Dr. Bennett (Voice: Charon): ER resident, dry playful banter.
#### TRANSCRIPT
Narrator: Two in the morning at the trauma ward nurses' station.
Miller: [low, voiced] "You look like hell tonight, Doc."
Bennett: [tight] "Flattery won't get you free coffee, Officer."
"""
        speakers, _ = parse_dialogue_turns(prompt)
        self.assertEqual(speakers["Miller"], "am_onyx")
        self.assertEqual(speakers["Bennett"], "am_echo")
        self.assertEqual(len(set(speakers.values())), 3)

    def test_render_part_raises_clear_error_without_tts_engine(self):
        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_err"))
        orchestrator.fish_audio.api_key = ""
        orchestrator.gemini_tts._client = None
        scene = SceneSpec(
            scene_id="scene_no_engine",
            title="No Engine Test",
            setting="Quiet room",
            intimacy_level="none",
            characters={"Julian": {"voice": "Algenib", "profile": "Grounded"}},
            transcript="Julian: Testing missing engine.",
        )
        with (
            patch("local_neural_tts.synthesize_speech_local", side_effect=LocalTTSUnavailableError("missing")),
            self.assertRaises(LocalTTSUnavailableError) as ctx,
        ):
            orchestrator.render_part(
                1, scene, "Julian: Testing missing engine.", "fish_audio", self.work_dir / "orch_err"
            )
        self.assertIn("scene_no_engine", str(ctx.exception))
        self.assertIn("no local TTS engine", str(ctx.exception))

    def test_fish_audio_preserves_plain_prose_before_colon(self):
        captured_payloads = []

        class _FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return b"WAVDATA"

        def _fake_urlopen(req, timeout=90.0):
            del timeout
            captured_payloads.append(json.loads(req.data.decode("utf-8")))
            return _FakeResponse()

        client = FishAudioClient(api_key="test-key")
        with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
            client.synthesize("Remember this: bring your coat.")
            client.synthesize("Warning: stay back.")
            client.synthesize(
                "Julian: [sighs] Remember this: bring your coat.",
                known_speakers=["Julian"],
            )
            client.synthesize("#### TRANSCRIPT\nWarning: stay back.")
            client.synthesize(
                "### DIRECTOR'S NOTES\n- Julian (Voice: Algenib): Grounded\n"
                "#### TRANSCRIPT\nJulian: Stay here.\nWarning: stay back."
            )
            client.synthesize(
                "#### TRANSCRIPT\nJulian: [sighs] Stay here.\nWarning: stay back.",
                known_speakers=["Julian"],
            )

        self.assertEqual(captured_payloads[0]["text"], "Remember this: bring your coat.")
        self.assertEqual(captured_payloads[1]["text"], "Warning: stay back.")
        self.assertEqual(captured_payloads[2]["text"], "Remember this: bring your coat.")
        self.assertEqual(captured_payloads[3]["text"], "Warning: stay back.")
        self.assertEqual(captured_payloads[4]["text"], "Stay here. Warning: stay back.")
        self.assertEqual(captured_payloads[5]["text"], "Stay here. Warning: stay back.")

    def test_fish_audio_skips_empty_after_stripping(self):
        client = FishAudioClient(api_key="test-key")
        out_wav = self.work_dir / "should_not_exist.wav"

        with patch("urllib.request.urlopen") as mock_urlopen:
            res_cue_only = client.synthesize(
                "Julian: [sighs]",
                output_path=str(out_wav),
                known_speakers=["Julian"],
            )
            res_metadata_only = client.synthesize(
                "### DIRECTOR'S NOTES\n- Julian (Voice: Algenib): Grounded\n#### TRANSCRIPT\n[sighs]",
                output_path=str(out_wav),
            )

        self.assertEqual(res_cue_only, b"")
        self.assertEqual(res_metadata_only, b"")
        self.assertFalse(out_wav.exists())
        mock_urlopen.assert_not_called()

        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_empty"))
        orchestrator.fish_audio.api_key = "test-key"
        scene = SceneSpec(
            scene_id="scene_empty_chunk",
            title="Empty Chunk",
            setting="Room",
            intimacy_level="none",
            characters={"Julian": {"voice": "Algenib", "profile": "Grounded"}},
            transcript="Julian: [sighs]",
        )
        with patch("urllib.request.urlopen") as mock_orch_urlopen:
            part_path, next_id = orchestrator.render_part(
                1, scene, "Julian: [sighs]", "fish_audio", self.work_dir / "orch_empty"
            )
        self.assertIsNone(part_path)
        self.assertIsNone(next_id)
        mock_orch_urlopen.assert_not_called()

    def test_local_neural_tts_parses_inline_bracketed_speaker_tags(self):
        transcript = "[A] Hello.\n[B] Good morning.\n[tight] Stay right there."
        speakers, turns = parse_dialogue_turns(transcript)
        self.assertEqual(set(speakers.keys()), {"A", "B"})
        self.assertEqual(
            [(sp, txt) for sp, txt, _ in turns],
            [("A", "Hello."), ("B", "Good morning."), ("B", "Stay right there.")],
        )

    def test_local_neural_tts_keeps_fallback_voice_stable_across_chunks(self):
        chunk1 = (
            "# AUDIO PROFILE: Scene\n"
            "### DIRECTOR'S NOTES\n"
            "- A (Voice: Algenib): Lead\n"
            "- B (Voice: Puck): Partner\n"
            "#### TRANSCRIPT\n"
            "Narrator: Opening line.\n"
            "A: Hello.\n"
        )
        chunk2 = (
            "# AUDIO PROFILE: Scene\n"
            "### DIRECTOR'S NOTES\n"
            "- A (Voice: Algenib): Lead\n"
            "- B (Voice: Puck): Partner\n"
            "#### TRANSCRIPT\n"
            "B: Reply.\n"
            "Narrator: Closing line.\n"
        )
        sp1, _ = parse_dialogue_turns(chunk1)
        sp2, _ = parse_dialogue_turns(chunk2)
        self.assertEqual(sp1["Narrator"], sp2["Narrator"])
        self.assertNotIn(sp1["Narrator"], (sp1["A"], sp2["B"]))

    def test_kokoro_subprocess_inherits_caller_hf_home(self):
        import local_neural_tts

        captured_envs = []

        class _FakeProc:
            returncode = 0
            stderr = ""

        def _fake_run(*_args, **kwargs):
            captured_envs.append(kwargs["env"])
            return _FakeProc()

        out_wav = str(self.work_dir / "kokoro_out.wav")
        with open(out_wav, "wb") as f:
            f.write(b"0" * 3000)

        clean_env = {k: v for k, v in os.environ.items() if k != "HF_HOME"}
        with (
            patch.dict(os.environ, clean_env, clear=True),
            patch("local_neural_tts.subprocess.run", side_effect=_fake_run),
        ):
            ok_unset = local_neural_tts._synthesize_with_kokoro_subprocess(
                sys.executable, {"Narrator": "am_puck"}, [("Narrator", "Hi", 0.2)], out_wav
            )
        self.assertTrue(ok_unset)
        self.assertNotIn("HF_HOME", captured_envs[0])

        sentinel_hf_home = str(self.work_dir / "sentinel_hf_home")
        with (
            patch.dict(os.environ, {**clean_env, "HF_HOME": sentinel_hf_home}, clear=True),
            patch("local_neural_tts.subprocess.run", side_effect=_fake_run),
        ):
            ok_set = local_neural_tts._synthesize_with_kokoro_subprocess(
                sys.executable, {"Narrator": "am_puck"}, [("Narrator", "Hi", 0.2)], out_wav
            )
        self.assertTrue(ok_set)
        self.assertEqual(captured_envs[1].get("HF_HOME"), sentinel_hf_home)

    def test_piper_pitch_presets_independent_of_speaker_order(self):
        import local_neural_tts

        piper_bin = str(self.work_dir / "fake_piper_pitch")
        pathlib.Path(piper_bin).write_text("#!/bin/sh\n", encoding="utf-8")
        voice_dir = self.work_dir / "piper_voices_pitch"
        voice_dir.mkdir(exist_ok=True)
        (voice_dir / "en_US-ryan-high.onnx").write_bytes(b"onnx")

        recorded_filters = []

        class _ProcRes:
            returncode = 0
            stderr = ""

        def _fake_run(cmd, **_kwargs):
            if cmd[0] == piper_bin:
                out_idx = cmd.index("--output_file") + 1
                pathlib.Path(cmd[out_idx]).write_bytes(b"RIFF" + b"0" * 2500)
            elif cmd[0] == "ffmpeg" and "-af" in cmd:
                recorded_filters.append(cmd[cmd.index("-af") + 1])
            elif cmd[0] == "ffmpeg":
                pathlib.Path(cmd[-1]).write_bytes(b"RIFF" + b"0" * 3000)
            return _ProcRes()

        with (
            patch.object(local_neural_tts, "PIPER_BIN_CANDIDATES", [piper_bin]),
            patch.object(local_neural_tts, "PIPER_VOICE_DIR", voice_dir),
            patch("local_neural_tts.subprocess.run", side_effect=_fake_run),
        ):
            ok1 = local_neural_tts._synthesize_with_piper(
                {"Narrator": "am_puck", "Ewan": "am_echo"},
                [("Narrator", "Line 1", 0.2), ("Ewan", "Line 2", 0.2)],
                str(self.work_dir / "order1.wav"),
            )
            ok2 = local_neural_tts._synthesize_with_piper(
                {"Ewan": "am_echo", "Narrator": "am_puck"},
                [("Ewan", "Line 2", 0.2), ("Narrator", "Line 1", 0.2)],
                str(self.work_dir / "order2.wav"),
            )

        self.assertTrue(ok1)
        self.assertTrue(ok2)
        # Narrator is index 0 in order1 and index 1 in order2; pitch multiplier must remain 1.000
        self.assertIn("asetrate=22050*1.000", recorded_filters[0])
        self.assertIn("asetrate=22050*1.000", recorded_filters[3])
        self.assertIn("asetrate=22050*0.880", recorded_filters[1])
        self.assertIn("asetrate=22050*0.880", recorded_filters[2])

    def test_piper_rejects_incomplete_turn_and_falls_back_on_error(self):
        import local_neural_tts

        piper_bin = str(self.work_dir / "fake_piper")
        pathlib.Path(piper_bin).write_text("#!/bin/sh\n", encoding="utf-8")
        voice_dir = self.work_dir / "piper_voices"
        voice_dir.mkdir(exist_ok=True)
        (voice_dir / "en_US-ryan-high.onnx").write_bytes(b"onnx")

        call_count = {"n": 0}

        class _ProcRes:
            def __init__(self, rc, stderr=""):
                self.returncode = rc
                self.stderr = stderr

        def _fake_piper_run(cmd, **_kwargs):
            if cmd[0] == piper_bin:
                call_count["n"] += 1
                if call_count["n"] == 1:
                    out_idx = cmd.index("--output_file") + 1
                    pathlib.Path(cmd[out_idx]).write_bytes(b"RIFF" + b"0" * 2500)
                    return _ProcRes(0)
                return _ProcRes(1, "boom")
            return _ProcRes(0)

        out_wav = str(self.work_dir / "piper_partial.wav")
        with (
            patch.object(local_neural_tts, "PIPER_BIN_CANDIDATES", [piper_bin]),
            patch.object(local_neural_tts, "PIPER_VOICE_DIR", voice_dir),
            patch("local_neural_tts.subprocess.run", side_effect=_fake_piper_run),
        ):
            ok = local_neural_tts._synthesize_with_piper(
                {"A": "am_puck", "B": "am_onyx"},
                [("A", "First", 0.2), ("B", "Second", 0.2)],
                out_wav,
            )
        self.assertFalse(ok)
        self.assertFalse(os.path.exists(out_wav))

        # Timeout in Piper with prefer_fast=True must fall through to Kokoro
        with (
            patch.object(local_neural_tts, "PIPER_BIN_CANDIDATES", [piper_bin]),
            patch.object(local_neural_tts, "PIPER_VOICE_DIR", voice_dir),
            patch(
                "local_neural_tts.subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="piper", timeout=60),
            ),
            patch("local_neural_tts._find_kokoro_python", return_value="/fake/python"),
            patch("local_neural_tts._synthesize_with_kokoro_subprocess", return_value=True) as mock_kokoro,
        ):
            res = local_neural_tts.synthesize_speech_local(
                "A: Hello.", str(self.work_dir / "fallback.wav"), prefer_fast=True
            )
        self.assertTrue(res.endswith("fallback.wav"))
        self.assertEqual(mock_kokoro.call_count, 1)

    def test_pilot_and_sync_invalidate_legacy_cache_and_write_atomically(self):
        import produce_pilot_deliverables as ppd
        import sync_public_audio as spa

        # 1. Legacy sine-wave part without speech-v1 marker is regenerated
        part_wav = self.work_dir / "legacy_part.wav"
        part_wav.write_bytes(b"SINE" * 500)  # 2000 bytes, no marker

        client = GeminiTTSClient()
        client._client = None

        def _fake_synth(_prompt, tmp_out, **_kwargs):
            pathlib.Path(tmp_out).write_bytes(b"SPEECH" * 400)
            return tmp_out

        with patch("produce_pilot_deliverables.synthesize_speech_local", side_effect=_fake_synth) as mock_synth:
            ppd.render_or_synthesize_part(client, "Narrator: Hello.", str(part_wav))
            self.assertEqual(mock_synth.call_count, 1)
            self.assertTrue(ppd.is_speech_cache_fresh(part_wav))
            # Second run reuses fresh part
            ppd.render_or_synthesize_part(client, "Narrator: Hello.", str(part_wav))
            self.assertEqual(mock_synth.call_count, 1)

        # 2. Failed dialogue synthesis does not poison dialogue.wav cache; failed MP3 leaves existing MP3 intact
        pilot_dir = self.work_dir / "pilot_out"
        mp3_path = self.work_dir / "public_out" / "track.mp3"
        mp3_path.parent.mkdir(parents=True, exist_ok=True)
        mp3_path.write_bytes(b"GOOD_EXISTING_MP3" * 1000)

        def _failing_synth(_prompt, tmp_wav, **_kwargs):
            pathlib.Path(tmp_wav).write_bytes(b"PARTIAL")
            raise RuntimeError("synth crash")

        with (
            patch.object(spa, "PILOT_OUTPUT_DIR", pilot_dir),
            patch("sync_public_audio.synthesize_speech_local", side_effect=_failing_synth),
            self.assertRaises(RuntimeError),
        ):
            spa.render_spoken_scene_mp3(mp3_path, "room_tone", "Narrator: Hi", [], force=True)

        dialogue_wav = pilot_dir / "catalog_spoken" / "track" / "dialogue.wav"
        self.assertFalse(dialogue_wav.exists())
        self.assertFalse((pilot_dir / "catalog_spoken" / "track" / "dialogue.tmp.wav").exists())

        with (
            patch.object(spa, "PILOT_OUTPUT_DIR", pilot_dir),
            patch("sync_public_audio.synthesize_speech_local", side_effect=_fake_synth),
            patch("sync_public_audio.generate_synthetic_ambience"),
            patch("sync_public_audio.mix_soundtrack_and_sfx"),
            patch("produce_pilot_deliverables.subprocess.run", side_effect=subprocess.CalledProcessError(1, "ffmpeg")),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            spa.render_spoken_scene_mp3(mp3_path, "room_tone", "Narrator: Hi", [], force=True)

        # Existing MP3 must still hold original good bytes because convert_wav_to_mp3 encodes to a temp file
        self.assertTrue(mp3_path.read_bytes().startswith(b"GOOD_EXISTING_MP3"))
        self.assertFalse(mp3_path.with_name(".track.tmp.mp3").exists())

    def test_orchestrator_preserves_scene_voice_assignments_across_chunks(self):
        captured_prompts = []
        captured_overrides = []
        resolved_chunk_voices = []

        def _fake_synth(_prompt, out_wav, **_kwargs):
            overrides = _kwargs.get("voice_overrides")
            captured_prompts.append(_prompt)
            captured_overrides.append(dict(overrides) if overrides is not None else None)
            chunk_voices, _ = parse_dialogue_turns(_prompt, voice_overrides=overrides)
            resolved_chunk_voices.append(chunk_voices)
            pathlib.Path(out_wav).write_bytes(b"RIFF" + b"0" * 2500)
            return out_wav

        orchestrator = AudioPipelineOrchestrator(output_dir=str(self.work_dir / "orch_voices"))
        orchestrator.fish_audio.api_key = ""
        orchestrator.gemini_tts._client = None
        scene = SceneSpec(
            scene_id="scene_multi_chunk",
            title="Multi Chunk",
            setting="Room",
            intimacy_level="none",
            characters={
                "A": {"voice": "Algenib", "profile": "Lead"},
                "B": {"voice": "Puck", "profile": "Partner"},
            },
            transcript="Narrator: Start.\nA: Hey.\nC: Yo.\nNarrator: End.",
        )
        from qc_harness import AudioMetrics

        with (
            patch("local_neural_tts.synthesize_speech_local", side_effect=_fake_synth),
            patch("tts_orchestrator.stitch_parts"),
            patch.object(
                orchestrator.qc_harness,
                "evaluate_file",
                return_value=AudioMetrics(
                    file_path="out.wav",
                    file_name="out.wav",
                    duration_sec=2.0,
                    channels=1,
                    sample_rate=24000,
                    integrated_lufs=-16.0,
                    loudness_range_lu=4.0,
                    true_peak_dbfs=-1.2,
                    max_momentary_lufs=-14.0,
                    max_short_term_lufs=-15.0,
                    silence_count=0,
                    max_silence_duration=0.0,
                    longest_silence_start=0.0,
                    passed_qc=True,
                ),
            ),
        ):
            orchestrator.process_scene(scene)

        self.assertEqual(len(captured_overrides), 2)
        self.assertIsNotNone(captured_overrides[0])
        self.assertIsNot(captured_overrides[0], captured_overrides[1])
        self.assertIsNot(resolved_chunk_voices[0], resolved_chunk_voices[1])
        self.assertEqual(resolved_chunk_voices[0]["Narrator"], "am_adam")
        self.assertEqual(resolved_chunk_voices[1]["Narrator"], "am_adam")
        self.assertNotEqual(resolved_chunk_voices[1]["C"], resolved_chunk_voices[1]["Narrator"])

        # Confirm chunk 2 would drift without scene-level voice_overrides
        unpinned_chunk2_voices, _ = parse_dialogue_turns(captured_prompts[1])
        self.assertNotEqual(unpinned_chunk2_voices["Narrator"], resolved_chunk_voices[0]["Narrator"])


if __name__ == "__main__":
    unittest.main()
