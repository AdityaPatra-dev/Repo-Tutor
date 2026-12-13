# Word-level & frame-level Edge TTS synchronization
"""Implementation of word timing capture and frame synchronization for Repo-Tutor animations.

Captures Edge TTS WordBoundary events to generate precise timing data that can be mapped
to frame numbers for visual synchronization. All timing calculations assume 30fps as per the
project standard.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal, Optional, List, AsyncGenerator

from pydantic import BaseModel, Field, model_validator
from edge_tts import Communicate

# Pydantic models for timing data
class WordTiming(BaseModel):
    """Timing information for a single word in the synthesized audio."""
    word: str = Field(..., description="The word text")
    start_ms: int = Field(..., description="Start time in milliseconds")
    end_ms: int = Field(..., description="End time in milliseconds")
    start_frame: Optional[int] = Field(default=None, description="Start frame number at 30fps")
    end_frame: Optional[int] = Field(default=None, description="End frame number at 30fps")

    @model_validator(mode="after")
    def _populate_frames(self) -> "WordTiming":
        if self.start_frame is None:
            self.start_frame = ms_to_frame(self.start_ms)
        if self.end_frame is None:
            self.end_frame = ms_to_frame(self.end_ms)
        return self

    def to_dict(self) -> dict:
        """Return dict representation without computed fields for JSON serialization."""
        return {
            'word': self.word,
            'start_ms': self.start_ms,
            'end_ms': self.end_ms,
        }

class SceneTimingTrack(BaseModel):
    """Complete timing track for a scene, containing all word timings and metadata."""
    scene_id: str = Field(..., description="Unique identifier for the scene")
    fps: int = Field(default=30, description="Frames per second (default 30)")
    duration_ms: int = Field(default=0, description="Total duration in milliseconds")
    total_frames: Optional[int] = Field(default=None, description="Total frames at fps")
    words: List[WordTiming] = Field(default_factory=list, description="List of word timing entries")

    @model_validator(mode="after")
    def _populate_total_frames(self) -> "SceneTimingTrack":
        if self.total_frames is None:
            self.total_frames = ms_to_frame(self.duration_ms, self.fps)
        return self


def ms_to_frame(ms: int, fps: int = 30) -> int:
    """Convert milliseconds to frame number at given fps.

    Args:
        ms: Time in milliseconds
        fps: Frames per second (default 30)

    Returns:
        Frame number (0-indexed)
    """
    if ms < 0:
        return 0
    return math.floor(ms / 1000 * fps)

async def synthesize_with_word_timings(
    text: str,
    output_mp3: Path,
    output_timings_json: Path,
    voice: str = "en-US-AndrewNeural",
    fps: int = 30,
) -> SceneTimingTrack:
    """Synthesize audio with Edge TTS and capture word timing events.

    Args:
        text: Text to synthesize
        output_mp3: Path to save synthesized MP3 file
        output_timings_json: Path to save timing JSON file
        voice: Edge TTS voice identifier
        fps: Frames per second for timing calculations

    Returns:
        SceneTimingTrack containing all word timing information
    """
    try:
        communicate = Communicate(text, voice, boundary="WordBoundary")
    except TypeError:
        communicate = Communicate(text, voice)
    word_timings: List[WordTiming] = []
    audio_chunks: List[bytes] = []

    async for chunk in communicate.stream():
        if not isinstance(chunk, dict):
            continue
        if chunk.get('type') == 'audio' and chunk.get('data'):
            audio_chunks.append(chunk['data'])
        elif chunk.get('type') == 'WordBoundary':
            # WordBoundary provides offset and duration in 100-nanosecond ticks (10_000 ticks = 1 ms)
            offset_10k = int(chunk.get('offset', 0))
            duration_10k = int(chunk.get('duration', 0))

            # Convert to milliseconds
            start_ms = math.floor(offset_10k / 10_000)
            end_ms = math.floor((offset_10k + duration_10k) / 10_000)
            word_text = str(chunk.get('text', ''))

            # Clean up word text - remove punctuation, normalize whitespace
            word_text = ' '.join(word_text.split())
            word_text = ''.join(ch for ch in word_text if ch.isalnum() or ch.isspace())

            timing = WordTiming(
                word=word_text,
                start_ms=start_ms,
                end_ms=end_ms,
            )
            word_timings.append(timing)

    # Calculate total duration from last word end or stream duration
    total_duration_ms = word_timings[-1].end_ms if word_timings else 0

    track = SceneTimingTrack(
        scene_id=output_mp3.stem,
        fps=fps,
        duration_ms=total_duration_ms,
        words=word_timings,
    )

    # Write captured audio bytes in a single stream pass (fall back to .save() for mocks)
    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    if audio_chunks:
        output_mp3.write_bytes(b"".join(audio_chunks))
    else:
        await communicate.save(output_mp3)

    # Save timing data (excluding computed fields)
    timing_data = {
        'scene_id': track.scene_id,
        'fps': track.fps,
        'duration_ms': track.duration_ms,
        'words': [w.to_dict() for w in track.words],
    }
    with open(output_timings_json, 'w') as f:
        json.dump(timing_data, f, indent=2)

    return track

def resolve_word_trigger_frame(
    track: SceneTimingTrack,
    trigger_word: str,
    occurrence: int = 1,
) -> Optional[int]:
    """Find the start frame for a specific word occurrence.

    Args:
        track: SceneTimingTrack containing word timings
        trigger_word: Word to search for (case-insensitive, punctuation stripped)
        occurrence: Which occurrence to return (1-indexed)

    Returns:
        Start frame number or None if not found
    """
    if not track.words:
        return None

    trigger_word_clean = ' '.join(trigger_word.split()).lower()
    trigger_word_stripped = ''.join(ch for ch in trigger_word_clean if ch.isalnum() or ch.isspace())

    count = 0
    for word in track.words:
        word_clean = ' '.join(word.word.split()).lower()
        word_stripped = ''.join(ch for ch in word_clean if ch.isalnum() or ch.isspace())
        if word_stripped == trigger_word_stripped or trigger_word_stripped in word_stripped.split():
            count += 1
            if count == occurrence:
                return word.start_frame
    return None


class VisualCue(BaseModel):
    """Semantic visual cue linking a spoken phrase to a target visual object and lifecycle."""
    cue_id: str
    spoken_text: str
    target_id: str
    caption: str
    action: Literal["reveal", "highlight", "send_packet", "callout"] = "highlight"
    lifecycle: Literal["persistent", "temporary"] = "persistent"
    end_behavior: Literal["persist", "return_to_normal", "exit"] = "return_to_normal"
    edge_id: Optional[str] = None


class TimedVisualEvent(BaseModel):
    """Resolved frame-accurate visual event derived from VisualCue + SceneTimingTrack."""
    cue_id: str
    target_id: str
    caption: str
    action: Literal["reveal", "highlight", "send_packet", "callout"]
    lifecycle: Literal["persistent", "temporary"]
    end_behavior: Literal["persist", "return_to_normal", "exit"]
    start_ms: int
    end_ms: int
    start_frame: int
    end_frame: int
    edge_id: Optional[str] = None


def _clean_tokens(text: str) -> list[str]:
    cleaned = "".join(ch.lower() if (ch.isalnum() or ch.isspace()) else " " for ch in text)
    return [t for t in cleaned.split() if t]


def resolve_cues_to_events(
    track: SceneTimingTrack,
    cues: list[VisualCue],
    fps: int = 30,
) -> list[TimedVisualEvent]:
    """Resolve semantic VisualCues against WordBoundary timings into TimedVisualEvents."""
    if not cues:
        return []

    total_ms = max(1000, track.duration_ms or (track.words[-1].end_ms if track.words else 1000))
    total_frames = max(30, ms_to_frame(total_ms, fps))
    words = track.words

    events: list[TimedVisualEvent] = []
    cursor_idx = 0

    for i, cue in enumerate(cues):
        tokens = _clean_tokens(cue.spoken_text)
        matched_start_ms: Optional[int] = None
        matched_end_ms: Optional[int] = None

        if words and tokens:
            expected_idx = int(i * len(words) / max(1, len(cues)))
            window = max(12, len(words) // max(1, len(cues)))
            lo = max(cursor_idx, expected_idx - window)
            hi = min(len(words), expected_idx + window)
            anchor = tokens[0]
            for idx in range(lo, hi):
                w_toks = _clean_tokens(words[idx].word)
                if anchor in w_toks or any(t in w_toks for t in tokens[:2]):
                    matched_start_ms = words[idx].start_ms
                    end_idx = min(len(words) - 1, idx + max(1, len(tokens) - 1))
                    matched_end_ms = words[end_idx].end_ms
                    cursor_idx = idx + 1
                    break

        if matched_start_ms is None:
            # Proportional fallback around expected position if spoken_text wasn't matched
            slice_ms = total_ms // len(cues)
            matched_start_ms = i * slice_ms
            matched_end_ms = total_ms if i == len(cues) - 1 else (i + 1) * slice_ms

        start_f = ms_to_frame(matched_start_ms, fps)
        end_f = max(start_f + 30, ms_to_frame(matched_end_ms, fps))
        if end_f >= total_frames:
            end_f = total_frames - 1
            start_f = min(start_f, max(0, end_f - 30))

        events.append(
            TimedVisualEvent(
                cue_id=cue.cue_id,
                target_id=cue.target_id,
                caption=cue.caption,
                action=cue.action,
                lifecycle=cue.lifecycle,
                end_behavior=cue.end_behavior,
                start_ms=matched_start_ms,
                end_ms=matched_end_ms,
                start_frame=start_f,
                end_frame=end_f,
                edge_id=cue.edge_id,
            )
        )

    # Ensure contiguous coverage across [0, total_frames - 1] with >= min_hold frames per step
    min_hold = min(30, max(10, total_frames // max(1, len(events))))
    events[0].start_frame = 0
    for idx in range(1, len(events)):
        min_start = events[idx - 1].start_frame + min_hold
        max_start = total_frames - (len(events) - idx) * min_hold
        if events[idx].start_frame < min_start:
            events[idx].start_frame = min(max_start, min_start)
        elif events[idx].start_frame > max_start:
            events[idx].start_frame = max(min_start, max_start)
        events[idx - 1].end_frame = events[idx].start_frame - 1
    events[-1].end_frame = total_frames - 1
    return events


def format_timeline_report(track: SceneTimingTrack, events: list[TimedVisualEvent]) -> str:
    """Format a human-readable Timeline Report for debugging audio-visual sync."""
    lines = [
        f"Timeline Report: {track.scene_id} ({track.duration_ms}ms, {track.total_frames}f @ {track.fps}fps)",
        "-" * 78,
    ]
    for ev in events:
        lines.append(
            f"  [{ev.start_ms:5d}-{ev.end_ms:5d}ms | f{ev.start_frame:04d}-f{ev.end_frame:04d}] "
            f"{ev.cue_id:<18} target={ev.target_id:<18} {ev.action} ({ev.lifecycle}/{ev.end_behavior})"
        )
    return "\n".join(lines)


async def synthesize_segmented_audio(
    segments: list[str],
    output_mp3: Path,
    voice: str = "en-US-AndrewNeural",
    fps: int = 30,
) -> tuple[list[tuple[int, int]], int, list[WordTiming]]:
    """
    Synthesize each narration segment separately, decode to WAV to measure exact
    sample-accurate durations (zero MP3 frame-padding drift), concatenate losslessly,
    and encode output_mp3 once. Also captures WordBoundary timings for segment 0.
    Returns ([(start_frame, end_frame), ...], total_duration_ms, seg0_words).
    """
    import subprocess
    import tempfile
    import wave

    if not segments:
        return [], 0, []

    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    durations_ms: list[int] = []
    seg0_words: list[WordTiming] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        wav_paths: list[Path] = []
        for idx, text in enumerate(segments):
            part_mp3 = tmp_dir / f"seg_{idx:02d}.mp3"
            part_wav = tmp_dir / f"seg_{idx:02d}.wav"
            if idx == 0:
                try:
                    comm = Communicate(text.strip() or ".", voice, boundary="WordBoundary")
                except TypeError:
                    comm = Communicate(text.strip() or ".", voice)
                audio_chunks: list[bytes] = []
                async for chunk in comm.stream():
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("type") == "audio" and chunk.get("data"):
                        audio_chunks.append(chunk["data"])
                    elif chunk.get("type") == "WordBoundary":
                        off = int(chunk.get("offset", 0))
                        dur = int(chunk.get("duration", 0))
                        w_txt = "".join(
                            ch for ch in " ".join(str(chunk.get("text", "")).split())
                            if ch.isalnum() or ch.isspace()
                        )
                        seg0_words.append(
                            WordTiming(
                                word=w_txt,
                                start_ms=math.floor(off / 10_000),
                                end_ms=math.floor((off + dur) / 10_000),
                            )
                        )
                part_mp3.write_bytes(b"".join(audio_chunks))
            else:
                comm = Communicate(text.strip() or ".", voice)
                await comm.save(str(part_mp3))

            # Decode to 44.1kHz stereo WAV to eliminate MP3 encoder padding drift
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(part_mp3), "-ar", "44100", "-ac", "2", str(part_wav)],
                capture_output=True, check=True,
            )
            with wave.open(str(part_wav), "rb") as wf:
                dur_ms = max(250, int(round(wf.getnframes() / wf.getframerate() * 1000)))
            durations_ms.append(dur_ms)
            wav_paths.append(part_wav)

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in wav_paths),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(concat_txt), "-c:a", "libmp3lame", "-b:a", "192k", str(output_mp3),
            ],
            capture_output=True, check=True,
        )

    total_ms = sum(durations_ms)
    total_frames = max(30, ms_to_frame(total_ms, fps))
    windows: list[tuple[int, int]] = []
    cum_ms = 0
    for idx, dur in enumerate(durations_ms):
        start_f = ms_to_frame(cum_ms, fps)
        cum_ms += dur
        end_f = total_frames - 1 if idx == len(durations_ms) - 1 else max(start_f, ms_to_frame(cum_ms, fps) - 1)
        windows.append((start_f, end_f))
    return windows, total_ms, seg0_words

    trigger_word_clean = ' '.join(trigger_word.split()).lower()
    trigger_word_stripped = ''.join(ch for ch in trigger_word_clean if ch.isalnum() or ch.isspace())

    count = 0
    for word in track.words:
        word_clean = ' '.join(word.word.split()).lower()
        word_stripped = ''.join(ch for ch in word_clean if ch.isalnum() or ch.isspace())

        if word_stripped == trigger_word_stripped or trigger_word_stripped in word_stripped.split():
            count += 1
            if count == occurrence:
                return word.start_frame

    return None


class VisualCue(BaseModel):
    """Semantic visual cue linking a spoken phrase to a target visual object and lifecycle."""
    cue_id: str
    spoken_text: str
    target_id: str
    caption: str
    action: Literal["reveal", "highlight", "send_packet", "callout"] = "highlight"
    lifecycle: Literal["persistent", "temporary"] = "persistent"
    end_behavior: Literal["persist", "return_to_normal", "exit"] = "return_to_normal"
    edge_id: Optional[str] = None


class TimedVisualEvent(BaseModel):
    """Resolved frame-accurate visual event derived from VisualCue + SceneTimingTrack."""
    cue_id: str
    target_id: str
    caption: str
    action: Literal["reveal", "highlight", "send_packet", "callout"]
    lifecycle: Literal["persistent", "temporary"]
    end_behavior: Literal["persist", "return_to_normal", "exit"]
    start_ms: int
    end_ms: int
    start_frame: int
    end_frame: int
    edge_id: Optional[str] = None


def _clean_tokens(text: str) -> list[str]:
    cleaned = "".join(ch.lower() if (ch.isalnum() or ch.isspace()) else " " for ch in text)
    return [t for t in cleaned.split() if t]


def resolve_cues_to_events(
    track: SceneTimingTrack,
    cues: list[VisualCue],
    fps: int = 30,
) -> list[TimedVisualEvent]:
    """Resolve semantic VisualCues against WordBoundary timings into TimedVisualEvents."""
    if not cues:
        return []

    total_ms = max(1000, track.duration_ms or (track.words[-1].end_ms if track.words else 1000))
    total_frames = max(30, ms_to_frame(total_ms, fps))
    words = track.words

    events: list[TimedVisualEvent] = []
    cursor_idx = 0

    for i, cue in enumerate(cues):
        tokens = _clean_tokens(cue.spoken_text)
        matched_start_ms: Optional[int] = None
        matched_end_ms: Optional[int] = None

        if words and tokens:
            expected_idx = int(i * len(words) / max(1, len(cues)))
            window = max(12, len(words) // max(1, len(cues)))
            lo = max(cursor_idx, expected_idx - window)
            hi = min(len(words), expected_idx + window)
            anchor = tokens[0]
            for idx in range(lo, hi):
                w_toks = _clean_tokens(words[idx].word)
                if anchor in w_toks or any(t in w_toks for t in tokens[:2]):
                    matched_start_ms = words[idx].start_ms
                    end_idx = min(len(words) - 1, idx + max(1, len(tokens) - 1))
                    matched_end_ms = words[end_idx].end_ms
                    cursor_idx = idx + 1
                    break

        if matched_start_ms is None:
            # Proportional fallback around expected position if spoken_text wasn't matched
            slice_ms = total_ms // len(cues)
            matched_start_ms = i * slice_ms
            matched_end_ms = total_ms if i == len(cues) - 1 else (i + 1) * slice_ms

        start_f = ms_to_frame(matched_start_ms, fps)
        end_f = max(start_f + 30, ms_to_frame(matched_end_ms, fps))
        if end_f >= total_frames:
            end_f = total_frames - 1
            start_f = min(start_f, max(0, end_f - 30))

        events.append(
            TimedVisualEvent(
                cue_id=cue.cue_id,
                target_id=cue.target_id,
                caption=cue.caption,
                action=cue.action,
                lifecycle=cue.lifecycle,
                end_behavior=cue.end_behavior,
                start_ms=matched_start_ms,
                end_ms=matched_end_ms,
                start_frame=start_f,
                end_frame=end_f,
                edge_id=cue.edge_id,
            )
        )

    # Ensure contiguous coverage across [0, total_frames - 1] with >= min_hold frames per step
    min_hold = min(30, max(10, total_frames // max(1, len(events))))
    events[0].start_frame = 0
    for idx in range(1, len(events)):
        min_start = events[idx - 1].start_frame + min_hold
        max_start = total_frames - (len(events) - idx) * min_hold
        if events[idx].start_frame < min_start:
            events[idx].start_frame = min(max_start, min_start)
        elif events[idx].start_frame > max_start:
            events[idx].start_frame = max(min_start, max_start)
        events[idx - 1].end_frame = events[idx].start_frame - 1
    events[-1].end_frame = total_frames - 1
    return events


def format_timeline_report(track: SceneTimingTrack, events: list[TimedVisualEvent]) -> str:
    """Format a human-readable Timeline Report for debugging audio-visual sync."""
    lines = [
        f"Timeline Report: {track.scene_id} ({track.duration_ms}ms, {track.total_frames}f @ {track.fps}fps)",
        "-" * 78,
    ]
    for ev in events:
        lines.append(
            f"  [{ev.start_ms:5d}-{ev.end_ms:5d}ms | f{ev.start_frame:04d}-f{ev.end_frame:04d}] "
            f"{ev.cue_id:<18} target={ev.target_id:<18} {ev.action} ({ev.lifecycle}/{ev.end_behavior})"
        )
    return "\n".join(lines)


async def synthesize_segmented_audio(
    segments: list[str],
    output_mp3: Path,
    voice: str = "en-US-AndrewNeural",
    fps: int = 30,
) -> tuple[list[tuple[int, int]], int, list[WordTiming]]:
    """
    Synthesize each narration segment separately, decode to WAV to measure exact
    sample-accurate durations (zero MP3 frame-padding drift), concatenate losslessly,
    and encode output_mp3 once. Also captures WordBoundary timings for segment 0.
    Returns ([(start_frame, end_frame), ...], total_duration_ms, seg0_words).
    """
    import subprocess
    import tempfile
    import wave

    if not segments:
        return [], 0, []

    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    durations_ms: list[int] = []
    seg0_words: list[WordTiming] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        wav_paths: list[Path] = []
        for idx, text in enumerate(segments):
            part_mp3 = tmp_dir / f"seg_{idx:02d}.mp3"
            part_wav = tmp_dir / f"seg_{idx:02d}.wav"
            if idx == 0:
                try:
                    comm = Communicate(text.strip() or ".", voice, boundary="WordBoundary")
                except TypeError:
                    comm = Communicate(text.strip() or ".", voice)
                audio_chunks: list[bytes] = []
                async for chunk in comm.stream():
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("type") == "audio" and chunk.get("data"):
                        audio_chunks.append(chunk["data"])
                    elif chunk.get("type") == "WordBoundary":
                        off = int(chunk.get("offset", 0))
                        dur = int(chunk.get("duration", 0))
                        w_txt = "".join(
                            ch for ch in " ".join(str(chunk.get("text", "")).split())
                            if ch.isalnum() or ch.isspace()
                        )
                        seg0_words.append(
                            WordTiming(
                                word=w_txt,
                                start_ms=math.floor(off / 10_000),
                                end_ms=math.floor((off + dur) / 10_000),
                            )
                        )
                part_mp3.write_bytes(b"".join(audio_chunks))
            else:
                comm = Communicate(text.strip() or ".", voice)
                await comm.save(str(part_mp3))

            # Decode to 44.1kHz stereo WAV to eliminate MP3 encoder padding drift
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(part_mp3), "-ar", "44100", "-ac", "2", str(part_wav)],
                capture_output=True, check=True,
            )
            with wave.open(str(part_wav), "rb") as wf:
                dur_ms = max(250, int(round(wf.getnframes() / wf.getframerate() * 1000)))
            durations_ms.append(dur_ms)
            wav_paths.append(part_wav)

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in wav_paths),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(concat_txt), "-c:a", "libmp3lame", "-b:a", "192k", str(output_mp3),
            ],
            capture_output=True, check=True,
        )

    total_ms = sum(durations_ms)
    total_frames = max(30, ms_to_frame(total_ms, fps))
    windows: list[tuple[int, int]] = []
    cum_ms = 0
    for idx, dur in enumerate(durations_ms):
        start_f = ms_to_frame(cum_ms, fps)
        cum_ms += dur
        end_f = total_frames - 1 if idx == len(durations_ms) - 1 else max(start_f, ms_to_frame(cum_ms, fps) - 1)
        windows.append((start_f, end_f))
    return windows, total_ms, seg0_words
