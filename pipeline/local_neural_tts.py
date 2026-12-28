#!/usr/bin/env python3
"""Local Multi-Speaker Neural TTS Engine (Kokoro-82M & Piper ONNX).

Synthesizes natural multi-speaker adult male dialogue and narration from canonical
Director's Chair markdown prompts or raw transcripts when cloud TTS credentials
are not configured. Never generates sine-wave test tones.

Supported Backends:
1. Kokoro-82M (`hexgrad/Kokoro-82M`) via `kokoro` Python package (in active or
   sibling `.venv`) with distinct adult male voices (`am_onyx`, `am_adam`,
   `am_puck`, `am_fenrir`, `am_michael`, `am_liam`, `am_eric`, `am_echo`).
2. Piper Neural TTS (`/home/jgf2/.local/bin/piper` with `en_US-ryan-high.onnx`
   and `en_US-lessac-medium.onnx`) with speaker pitch/formant differentiation.
"""

import importlib.util
import json
import logging
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, Iterable, List, Optional, Tuple

logger = logging.getLogger("local_neural_tts")


class LocalTTSUnavailableError(RuntimeError):
    """Raised when no local TTS backend (Kokoro, Piper, or espeak-ng) is available."""


# Map canonical Gemini / Casting Matrix male voice archetypes to Kokoro-82M male voices
GEMINI_TO_KOKORO_VOICE: Dict[str, str] = {
    "Algenib": "am_onyx",        # Deep, rugged, dominant baritone/bass
    "Orus": "am_adam",           # Warm, gravelly, grounded baritone
    "Alnilam": "am_michael",     # Heavy, commanding male voice
    "Puck": "am_puck",           # Focused, compact partner tenor/baritone
    "Zubenelgenubi": "am_liam",  # Grounded adult male partner
    "Fenrir": "am_fenrir",       # Athletic, energetic, boisterous lead
    "Sadachbia": "am_eric",      # Confident, playful baritone
    "Charon": "am_echo",         # Steady, soothing, patient partner
    "Algieba": "bm_george",      # Deep, warm, steady resonance
    "Enceladus": "am_liam",      # Intimate, close-proximity male voice
}

# Fallback rotation of distinct Kokoro male voices when speaker isn't explicitly mapped
KOKORO_MALE_ROTATION: List[str] = [
    "am_puck",
    "am_onyx",
    "am_adam",
    "am_fenrir",
    "am_michael",
    "am_liam",
    "am_echo",
    "am_eric",
]

# Stable voice-indexed pitch multipliers for Piper fallback (independent of speaker order)
VOICE_PITCH_PRESETS: Dict[str, float] = {
    "am_onyx": 0.87,
    "am_adam": 0.87,
    "am_michael": 0.87,
    "am_fenrir": 0.93,
    "am_eric": 0.93,
    "am_puck": 1.00,
    "am_liam": 0.94,
    "am_echo": 0.88,
    "bm_george": 0.84,
}

# Inline paralinguistic cues and stage directions to strip or convert to natural pauses
INLINE_CUE_RE = re.compile(r"\[([^\]]+)\]")

KOKORO_VENV_CANDIDATES = [
    pathlib.Path("/mnt/1tb-nvme/gitext/voice/story-voice/.venv/bin/python"),
    pathlib.Path("/mnt/1tb-nvme/gitext/voice/story-voice/story_voice/.venv/bin/python"),
]

PIPER_BIN_CANDIDATES = [
    shutil.which("piper"),
    "/home/jgf2/.local/bin/piper",
]

PIPER_VOICE_DIR = pathlib.Path("/home/jgf2/.local/share/piper-voices")


# Non-speaker metadata prefixes that appear in Director's Notes / Audio Profile headers
FORBIDDEN_METADATA_SPEAKERS = {
    "style",
    "pace",
    "accent",
    "setting",
    "mood",
    "narrative perspective",
    "sample context",
    "audio profile",
    "the scene",
    "director's notes",
    "system preamble",
    "transcript",
}

TRANSCRIPT_HEADER_RE = re.compile(r"^\s*#{2,4}\s*TRANSCRIPT\b.*$", re.MULTILINE | re.IGNORECASE)
VOICE_DIRECTIVE_RE = re.compile(r"\([Vv]oice:\s*([A-Za-z0-9_-]+)\)")
VALID_VOICE_NAME_RE = re.compile(r"[A-Za-z0-9_-]+")
SPEAKER_NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_ ().'-]{0,28}")

METADATA_HEADER_MARKERS = (
    "SYSTEM PREAMBLE",
    "AUDIO PROFILE",
    "THE SCENE",
    "DIRECTOR'S NOTES",
    "SAMPLE CONTEXT",
)

PARALINGUISTIC_BRACKET_CUES = {
    "low, voiced",
    "tight",
    "breath catch",
    "heavy breath",
    "pant",
    "panting",
    "sighs",
    "gasp",
    "deep breath",
    "short pause",
    "medium pause",
    "long pause",
    "slow",
    "groan",
    "chuckles",
    "adoration",
    "interest",
    "whispers",
    "whispering",
    "exhales",
    "inhales",
    "murmurs",
    "laughs",
    "softly",
    "quietly",
    "breathes",
}


def isolate_transcript_section(prompt_or_text: str) -> str:
    """Extracts only the body below a standalone `##/###/#### TRANSCRIPT` header line.

    Uses a line-anchored regex (`^\\s*#{2,4}\\s*TRANSCRIPT\\b.*$`) so inline references
    such as `# SYSTEM PREAMBLE: ... under the #### TRANSCRIPT headers` never match.
    """
    m = TRANSCRIPT_HEADER_RE.search(prompt_or_text)
    if m:
        return prompt_or_text[m.end():].strip()
    return prompt_or_text.strip()


def extract_clean_spoken_text(
    prompt_or_text: str,
    known_speakers: Optional[Iterable[str]] = None,
    require_transcript_context: bool = False,
) -> str:
    """Returns pure spoken prose/dialogue stripped of all markdown headers, director notes,
    speaker prefixes, and bracketed stage directions (safe for Fish Audio, Piper, or any standard TTS)."""
    _, turns = parse_dialogue_turns(
        prompt_or_text,
        known_speakers=known_speakers,
        require_transcript_context=require_transcript_context,
    )
    return " ".join(utterance for _, utterance, _ in turns)


def _normalize_tokens(name: str) -> List[str]:
    return [tok.strip(".,").lower() for tok in name.split() if tok.strip(".,")]


def _match_by_surname(speaker: str, speaker_to_gemini: Dict[str, str]) -> Optional[str]:
    sp_tokens = _normalize_tokens(speaker)
    if not sp_tokens:
        return None
    sp_last = sp_tokens[-1]

    candidate_voices = set()
    for k, v in speaker_to_gemini.items():
        k_tokens = _normalize_tokens(k)
        if k_tokens and k_tokens[-1] == sp_last:
            candidate_voices.add(v)

    if len(candidate_voices) == 1:
        return next(iter(candidate_voices))
    return None


def _resolve_gemini_voice(speaker: str, speaker_to_gemini: Dict[str, str]) -> Optional[str]:
    """Resolves a transcript speaker label to an explicit Gemini voice assignment.

    Handles exact matches, case-insensitive matches, `Narrator` aliases, and
    titled names (e.g. `Officer Miller` / `Dr. Bennett` <-> `Miller` / `Bennett`)
    when the surname match is unambiguous.
    """
    if speaker in speaker_to_gemini:
        return speaker_to_gemini[speaker]

    sp_lower = speaker.strip().lower()
    exact_ci = next(
        (v for k, v in speaker_to_gemini.items() if k.strip().lower() == sp_lower),
        None,
    )
    if exact_ci is not None:
        return exact_ci

    if sp_lower == "narrator":
        narrator_voice = next(
            (v for k, v in speaker_to_gemini.items() if "narrator" in k.lower()),
            None,
        )
        if narrator_voice is not None:
            return narrator_voice

    return _match_by_surname(speaker, speaker_to_gemini)


def _register_speaker_alias(speaker_to_gemini: Dict[str, str], sp_raw: str, vc_raw: str) -> None:
    """Stores a speaker -> Gemini voice mapping plus parenthesized alias if present."""
    speaker_to_gemini[sp_raw] = vc_raw
    if "(" in sp_raw and ")" in sp_raw:
        base = sp_raw.split("(", 1)[0].strip()
        alias = sp_raw.split("(", 1)[1].split(")", 1)[0].strip()
        if base:
            speaker_to_gemini[base] = vc_raw
        if alias:
            speaker_to_gemini[alias] = vc_raw


def _parse_bullet_voice_line(line_s: str) -> Optional[Tuple[str, str]]:
    """Parses a single Director's Notes bullet line into (speaker_raw, voice_raw)."""
    if not line_s or line_s.startswith("#") or line_s[0] not in ("-", "*"):
        return None

    m_voice = VOICE_DIRECTIVE_RE.search(line_s)
    if m_voice:
        sp_raw = line_s[:m_voice.start()].lstrip("*- \t").strip("* ")
        return (sp_raw, m_voice.group(1).strip()) if sp_raw else None

    if ":" not in line_s:
        return None
    left, vc_part = line_s.rsplit(":", 1)
    vc_raw = vc_part.strip()
    sp_raw = left.lstrip("*- \t").strip("* ")
    if sp_raw and VALID_VOICE_NAME_RE.fullmatch(vc_raw) and sp_raw.lower() not in FORBIDDEN_METADATA_SPEAKERS:
        return sp_raw, vc_raw
    return None


def _extract_speaker_voices(text: str) -> Dict[str, str]:
    """Extracts explicit voice assignments from Director's Notes bullet lines."""
    speaker_to_gemini: Dict[str, str] = {}
    for raw_line in text.splitlines():
        parsed = _parse_bullet_voice_line(raw_line.strip())
        if parsed:
            _register_speaker_alias(speaker_to_gemini, parsed[0], parsed[1])
    return speaker_to_gemini


def _compute_pause_after(utterance: str) -> float:
    """Determines trailing pause duration from inline paralinguistic cues."""
    cues = [c.lower().strip() for c in INLINE_CUE_RE.findall(utterance)]
    if any("long pause" in c for c in cues):
        return 0.75
    if any("medium pause" in c for c in cues):
        return 0.50
    if any(c in ("heavy breath", "deep breath", "sighs", "pant") for c in cues):
        return 0.40
    return 0.28


def _clean_utterance(utterance: str) -> str:
    """Strips inline bracketed cues and quote punctuation while keeping apostrophes."""
    cleaned = INLINE_CUE_RE.sub(" ", utterance)
    cleaned = cleaned.replace('"', " ").replace("“", " ").replace("”", " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _next_metadata_state(line: str, in_metadata_block: bool) -> bool:
    """Updates metadata block state based on a markdown heading line."""
    header_upper = line.lstrip("#").strip().upper()
    if any(h in header_upper for h in METADATA_HEADER_MARKERS):
        return True
    if "TRANSCRIPT" in header_upper:
        return False
    return in_metadata_block


def _extract_leading_bracketed_speaker(line: str) -> Tuple[Optional[str], str]:
    """Returns (speaker_name, trailing_text) if line starts with a bracketed speaker tag."""
    if not line.startswith("["):
        return None, line
    end_idx = line.find("]", 1)
    if end_idx == -1:
        return None, line
    inner = line[1:end_idx].strip()
    rest = line[end_idx + 1:].strip()
    inner_l = inner.lower()
    if (
        not inner
        or ":" in inner
        or "," in inner
        or inner_l in PARALINGUISTIC_BRACKET_CUES
        or inner_l in FORBIDDEN_METADATA_SPEAKERS
        or not SPEAKER_NAME_RE.fullmatch(inner)
    ):
        return None, line
    return inner, rest


def _is_established_speaker_label(
    cand_s: str,
    speaker_to_gemini: Dict[str, str],
    known_speakers: Optional[Iterable[str]] = None,
    allow_unlisted_proper_names: bool = True,
) -> bool:
    """Checks whether a colon prefix is a speaker label rather than ordinary prose."""
    if not cand_s or not SPEAKER_NAME_RE.fullmatch(cand_s):
        return False
    if cand_s.lower() == "narrator":
        return True
    if _resolve_gemini_voice(cand_s, speaker_to_gemini) is not None:
        return True
    if known_speakers:
        known_map = {sp.strip(): sp.strip() for sp in known_speakers if sp and sp.strip()}
        if _resolve_gemini_voice(cand_s, known_map) is not None:
            return True
    if not allow_unlisted_proper_names:
        return False
    tokens = cand_s.split()
    return len(tokens) <= 3 and all(tok[0].isupper() or tok[0].isdigit() for tok in tokens)


def _split_speaker_utterance(
    line: str,
    current_speaker: str,
    speaker_to_gemini: Optional[Dict[str, str]] = None,
    known_speakers: Optional[Iterable[str]] = None,
    allow_colon_speaker_strip: bool = True,
    allow_unlisted_proper_names: bool = True,
) -> Tuple[str, str, bool]:
    """Splits a transcript line into (speaker, utterance, should_skip)."""
    cand, sep, rest = line.partition(":")
    cand_s = cand.strip()
    if sep == ":" and cand_s.lower() in FORBIDDEN_METADATA_SPEAKERS:
        return current_speaker, "", True
    if (
        allow_colon_speaker_strip
        and sep == ":"
        and _is_established_speaker_label(
            cand_s,
            speaker_to_gemini or {},
            known_speakers=known_speakers,
            allow_unlisted_proper_names=allow_unlisted_proper_names,
        )
    ):
        return cand_s, rest.strip(), False
    return current_speaker, line, False


def _should_skip_transcript_line(line: str, in_metadata_block: bool) -> Tuple[bool, bool]:
    """Returns (skip_line, next_in_metadata_block) for empty/comment/header/directive lines."""
    if not line or line.startswith("<!--"):
        return True, in_metadata_block
    if line.startswith("#"):
        return True, _next_metadata_state(line, in_metadata_block)
    if in_metadata_block:
        return True, True
    if line.startswith(("- ", "* ")) and ("(voice:" in line.lower() or "**" in line):
        return True, False
    return False, False


def _has_transcript_context(
    prompt_or_text: str,
    speaker_to_gemini: Dict[str, str],
    known_speakers: Optional[Iterable[str]],
) -> bool:
    """Returns True when text carries transcript structure or explicit speaker context."""
    if known_speakers and any(sp and sp.strip() for sp in known_speakers):
        return True
    if speaker_to_gemini or TRANSCRIPT_HEADER_RE.search(prompt_or_text):
        return True
    for raw_line in prompt_or_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.lower().startswith("narrator:"):
            return True
        bracketed_sp, _ = _extract_leading_bracketed_speaker(line)
        if bracketed_sp is not None:
            return True
    return False


def _parse_transcript_lines(
    transcript_body: str,
    speaker_to_gemini: Optional[Dict[str, str]] = None,
    known_speakers: Optional[Iterable[str]] = None,
    allow_colon_speaker_strip: bool = True,
    allow_unlisted_proper_names: bool = True,
) -> List[Tuple[str, str, float]]:
    """Parses isolated transcript lines into (speaker, cleaned_text, pause_sec) turns."""
    turns: List[Tuple[str, str, float]] = []
    current_speaker = "Narrator"
    in_metadata_block = False

    for raw_line in transcript_body.splitlines():
        line = raw_line.strip()
        skip_meta, in_metadata_block = _should_skip_transcript_line(line, in_metadata_block)
        if skip_meta:
            continue

        bracketed_sp, after_bracket = _extract_leading_bracketed_speaker(line)
        if bracketed_sp is not None:
            current_speaker = bracketed_sp
            if not after_bracket:
                continue
            line = after_bracket

        current_speaker, utterance, skip_line = _split_speaker_utterance(
            line,
            current_speaker,
            speaker_to_gemini=speaker_to_gemini,
            known_speakers=known_speakers,
            allow_colon_speaker_strip=allow_colon_speaker_strip,
            allow_unlisted_proper_names=allow_unlisted_proper_names,
        )
        if skip_line or not utterance:
            continue

        pause_after = _compute_pause_after(utterance)
        cleaned = _clean_utterance(utterance)
        if cleaned:
            turns.append((current_speaker, cleaned, pause_after))

    return turns


def _apply_voice_overrides(
    ordered_speakers: List[str],
    voice_overrides: Optional[Dict[str, str]],
    speaker_to_kokoro: Dict[str, str],
    used_voices: List[str],
) -> None:
    """Applies scene-level preassigned voices and marks them as used."""
    if not voice_overrides:
        return
    for vc in voice_overrides.values():
        if vc not in used_voices:
            used_voices.append(vc)
    for sp in ordered_speakers:
        resolved = _resolve_gemini_voice(sp, voice_overrides)
        if resolved:
            speaker_to_kokoro[sp] = resolved


def _claim_explicit_voices(
    ordered_speakers: List[str],
    speaker_to_gemini: Dict[str, str],
    speaker_to_kokoro: Dict[str, str],
    used_voices: List[str],
) -> None:
    """Assigns explicit Gemini->Kokoro voices and reserves silent scene characters' voices."""
    for sp in ordered_speakers:
        if sp in speaker_to_kokoro:
            continue
        gem_voice = _resolve_gemini_voice(sp, speaker_to_gemini)
        mapped = GEMINI_TO_KOKORO_VOICE.get(gem_voice) if gem_voice else None
        if mapped and mapped not in used_voices:
            speaker_to_kokoro[sp] = mapped
            used_voices.append(mapped)

    for gem_voice in speaker_to_gemini.values():
        mapped = GEMINI_TO_KOKORO_VOICE.get(gem_voice)
        if mapped and mapped not in used_voices:
            used_voices.append(mapped)


def _assign_kokoro_voices(
    turns: List[Tuple[str, str, float]],
    speaker_to_gemini: Dict[str, str],
    voice_overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Maps speakers to distinct Kokoro voices, pre-claiming all explicit scene voices first."""
    speaker_to_kokoro: Dict[str, str] = {}
    used_voices: List[str] = []
    ordered_speakers = list(dict.fromkeys(sp for sp, _, _ in turns))

    _apply_voice_overrides(ordered_speakers, voice_overrides, speaker_to_kokoro, used_voices)
    _claim_explicit_voices(ordered_speakers, speaker_to_gemini, speaker_to_kokoro, used_voices)

    for sp in ordered_speakers:
        if sp in speaker_to_kokoro:
            continue
        avail = [v for v in KOKORO_MALE_ROTATION if v not in used_voices]
        chosen = avail[0] if avail else KOKORO_MALE_ROTATION[len(speaker_to_kokoro) % len(KOKORO_MALE_ROTATION)]
        speaker_to_kokoro[sp] = chosen
        used_voices.append(chosen)

    return speaker_to_kokoro


def parse_dialogue_turns(
    prompt_or_text: str,
    known_speakers: Optional[Iterable[str]] = None,
    voice_overrides: Optional[Dict[str, str]] = None,
    require_transcript_context: bool = False,
) -> Tuple[Dict[str, str], List[Tuple[str, str, float]]]:
    """Parses a canonical markdown prompt or plain transcript into speaker-attributed turns.

    Guarantees that `# SYSTEM PREAMBLE`, `# AUDIO PROFILE`, `### THE SCENE`, and
    `### DIRECTOR'S NOTES` (Style, Pace, Accent, bulleted character descriptions)
    are NEVER included in spoken turns.

    Returns:
        (speaker_to_kokoro_voice, turns)
        where each turn is (speaker_name, spoken_text, pause_after_sec).
    """
    text = prompt_or_text.strip()
    speaker_to_gemini = _extract_speaker_voices(text)
    transcript_body = isolate_transcript_section(text)
    has_header = bool(TRANSCRIPT_HEADER_RE.search(text))
    if require_transcript_context:
        in_transcript = _has_transcript_context(text, speaker_to_gemini, known_speakers)
        allow_colon_strip = in_transcript
        allow_unlisted = has_header
    else:
        allow_colon_strip = True
        allow_unlisted = True

    turns = _parse_transcript_lines(
        transcript_body,
        speaker_to_gemini=speaker_to_gemini,
        known_speakers=known_speakers,
        allow_colon_speaker_strip=allow_colon_strip,
        allow_unlisted_proper_names=allow_unlisted,
    )
    speaker_to_kokoro = _assign_kokoro_voices(
        turns,
        speaker_to_gemini,
        voice_overrides=voice_overrides,
    )
    return speaker_to_kokoro, turns


def _find_kokoro_python() -> Optional[str]:
    """Finds a Python interpreter that has `kokoro` and `soundfile` installed."""
    if importlib.util.find_spec("kokoro") is not None and importlib.util.find_spec("soundfile") is not None:
        return sys.executable

    for candidate in KOKORO_VENV_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    return None


def has_local_tts_engine() -> bool:
    """Returns True if Kokoro, Piper ONNX, or espeak-ng/espeak is available locally."""
    if _find_kokoro_python() is not None:
        return True
    piper_bin = next((p for p in PIPER_BIN_CANDIDATES if p and os.path.exists(p)), None)
    if piper_bin and (PIPER_VOICE_DIR / "en_US-ryan-high.onnx").exists():
        return True
    return bool(shutil.which("espeak-ng") or shutil.which("espeak"))


def _synthesize_with_kokoro_subprocess(
    kokoro_python: str,
    speaker_to_voice: Dict[str, str],
    turns: List[Tuple[str, str, float]],
    output_wav: str,
    speed: float = 0.94,
) -> bool:
    """Runs Kokoro-82M multi-speaker synthesis via the Kokoro Python environment."""
    payload = {
        "speaker_to_voice": speaker_to_voice,
        "turns": turns,
        "output_wav": os.path.abspath(output_wav),
        "speed": speed,
    }

    helper_code = """
import json, sys, numpy as np, soundfile as sf, torch
from kokoro import KPipeline

data = json.loads(sys.stdin.read())
speaker_to_voice = data["speaker_to_voice"]
turns = data["turns"]
output_wav = data["output_wav"]
speed = float(data.get("speed", 0.94))

pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
sample_rate = 24000
segments = []

for speaker, text, pause_sec in turns:
    voice = speaker_to_voice.get(speaker, "am_puck")
    # Adjust speed slightly per voice for natural contrast
    sp_speed = speed * (0.95 if voice in ("am_onyx", "am_adam", "am_michael") else 1.0)
    for _, _, audio in pipe(text, voice=voice, speed=sp_speed):
        if audio is not None and len(audio) > 0:
            arr = audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio, dtype=np.float32)
            segments.append(arr)
    if pause_sec > 0:
        segments.append(np.zeros(int(sample_rate * pause_sec), dtype=np.float32))

if not segments:
    sys.exit(2)

full_audio = np.concatenate(segments, axis=0)
sf.write(output_wav, full_audio, sample_rate, subtype="PCM_16")
"""
    venv_dir = str(pathlib.Path(kokoro_python).parent.parent)
    venv_bin = str(pathlib.Path(kokoro_python).parent)
    env = os.environ.copy()
    env["VIRTUAL_ENV"] = venv_dir
    env["PATH"] = f"{venv_bin}:{env.get('PATH', '')}"

    try:
        res = subprocess.run(
            [kokoro_python, "-c", helper_code],
            input=json.dumps(payload),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            timeout=180,
        )
        if res.returncode == 0 and os.path.exists(output_wav) and os.path.getsize(output_wav) > 2000:
            return True
        logger.warning("Kokoro subprocess returned %d: %s", res.returncode, res.stderr[-400:])
    except (subprocess.SubprocessError, OSError, ValueError) as e:
        logger.warning("Kokoro synthesis exception: %s", e)
    if os.path.exists(output_wav):
        os.remove(output_wav)
    return False


def _speaker_pitch_for_voice(voice: str) -> float:
    """Selects a deterministic Piper pitch multiplier from the assigned voice ID."""
    if voice in VOICE_PITCH_PRESETS:
        return VOICE_PITCH_PRESETS[voice]
    fallback_presets = [1.0, 0.88, 0.94, 0.84]
    return fallback_presets[sum(ord(ch) for ch in voice) % len(fallback_presets)]


def _synthesize_with_piper(
    speaker_to_voice: Dict[str, str],
    turns: List[Tuple[str, str, float]],
    output_wav: str,
) -> bool:
    """Fallback local neural synthesis using Piper ONNX (`en_US-ryan-high.onnx`)."""
    piper_bin = next((p for p in PIPER_BIN_CANDIDATES if p and os.path.exists(p)), None)
    ryan_model = PIPER_VOICE_DIR / "en_US-ryan-high.onnx"
    if not piper_bin or not ryan_model.exists() or not turns:
        return False

    speaker_pitch: Dict[str, float] = {
        sp: _speaker_pitch_for_voice(v) for sp, v in speaker_to_voice.items()
    }

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            part_files: List[str] = []
            for idx, (speaker, text, pause_sec) in enumerate(turns):
                raw_turn = os.path.join(tmpdir, f"turn_{idx:03d}_raw.wav")
                proc_turn = os.path.join(tmpdir, f"turn_{idx:03d}.wav")
                res = subprocess.run(
                    [
                        piper_bin,
                        "--model", str(ryan_model),
                        "--output_file", raw_turn,
                        "--length_scale", "1.18",
                        "--sentence_silence", "0.40",
                    ],
                    input=text,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=60,
                )
                if res.returncode != 0 or not os.path.exists(raw_turn):
                    logger.warning(
                        "Piper turn %d failed (code %d): %s",
                        idx,
                        res.returncode,
                        (res.stderr or "")[-200:],
                    )
                    return False

                pitch = speaker_pitch.get(speaker, 1.0)
                pad_ms = max(450, int(pause_sec * 1000))
                af = (
                    f"asetrate=22050*{pitch:.3f},aresample=24000,atempo={0.92 / max(0.8, min(1.2, pitch)):.3f},"
                    f"apad=pad_dur={pad_ms}ms"
                )
                subprocess.run(
                    ["ffmpeg", "-y", "-i", raw_turn, "-af", af, "-ar", "24000", "-ac", "1", proc_turn],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
                part_files.append(proc_turn)

            if not part_files:
                return False

            inputs: List[str] = []
            for p in part_files:
                inputs.extend(["-i", p])
            concat_str = "".join(f"[{i}:a]" for i in range(len(part_files)))
            filter_complex = f"{concat_str}concat=n={len(part_files)}:v=0:a=1[outa]"
            tmp_out = os.path.join(tmpdir, "piper_combined.wav")
            subprocess.run(
                ["ffmpeg", "-y", *inputs, "-filter_complex", filter_complex, "-map", "[outa]", "-ar", "24000", "-ac", "1", tmp_out],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            if not (os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 2000):
                return False
            shutil.move(tmp_out, output_wav)
            return True
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("Piper synthesis failed: %s", exc)
        if os.path.exists(output_wav):
            os.remove(output_wav)
        return False


def _synthesize_with_espeak(
    turns: List[Tuple[str, str, float]],
    output_wav: str,
) -> bool:
    """Last-resort spoken speech fallback via espeak-ng (for minimal CI containers)."""
    espeak_bin = shutil.which("espeak-ng") or shutil.which("espeak")
    if not espeak_bin or not turns:
        return False

    full_text = " ... ".join(t[1] for t in turns)
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_wav = os.path.join(tmpdir, "espeak_raw.wav")
            tmp_out = os.path.join(tmpdir, "espeak_out.wav")
            subprocess.run(
                [espeak_bin, "-v", "en-us+m3", "-p", "32", "-s", "145", "-w", raw_wav, full_text],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", raw_wav,
                    "-af", "highpass=f=80,lowpass=f=6500,volume=-6dB,apad=pad_dur=400ms",
                    "-ar", "24000", "-ac", "1", tmp_out,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            if not (os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 1000):
                return False
            shutil.move(tmp_out, output_wav)
            return True
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("espeak-ng synthesis failed: %s", exc)
        if os.path.exists(output_wav):
            os.remove(output_wav)
        return False


def synthesize_speech_local(
    prompt_or_text: str,
    output_wav: str,
    speed: float = 0.94,
    prefer_fast: bool = False,
    voice_overrides: Optional[Dict[str, str]] = None,
) -> str:
    """Synthesizes multi-speaker speech to `output_wav` using local neural TTS.

    Priority:
    1. Kokoro-82M multi-speaker neural TTS (unless `prefer_fast=True` and Piper is available)
    2. Piper ONNX neural TTS (`en_US-ryan-high.onnx`)
    3. espeak-ng spoken synthesis
    """
    out_dir = os.path.dirname(output_wav)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    speaker_to_voice, turns = parse_dialogue_turns(
        prompt_or_text,
        voice_overrides=voice_overrides,
    )
    logger.info(
        "Local neural TTS: %d dialogue turns across speakers %s",
        len(turns),
        speaker_to_voice,
    )

    piper_attempted = False
    if prefer_fast:
        piper_attempted = True
        if _synthesize_with_piper(speaker_to_voice, turns, output_wav):
            logger.info("Synthesized speech via Piper ONNX -> %s", output_wav)
            return output_wav

    kokoro_py = _find_kokoro_python()
    if kokoro_py and _synthesize_with_kokoro_subprocess(
        kokoro_py, speaker_to_voice, turns, output_wav, speed=speed
    ):
        logger.info("Synthesized multi-speaker speech via Kokoro-82M -> %s", output_wav)
        return output_wav

    if not piper_attempted and _synthesize_with_piper(speaker_to_voice, turns, output_wav):
        logger.info("Synthesized speech via Piper ONNX -> %s", output_wav)
        return output_wav

    if _synthesize_with_espeak(turns, output_wav):
        logger.info("Synthesized speech via espeak-ng -> %s", output_wav)
        return output_wav

    raise LocalTTSUnavailableError("No local TTS engine (Kokoro, Piper, or espeak-ng) succeeded.")
