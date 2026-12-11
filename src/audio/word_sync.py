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
from typing import Any, Optional, List, AsyncGenerator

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
    communicate = Communicate(text, voice)
    word_timings: List[WordTiming] = []
    start_time_ms = 0

    async for word_boundary in communicate.stream():
        if isinstance(word_boundary, dict) and word_boundary.get('type') == 'WordBoundary':
            # WordBoundary provides offset and duration in 100-nanosecond ticks (10_000 ticks = 1 ms)
            offset_10k = int(word_boundary.get('offset', 0))
            duration_10k = int(word_boundary.get('duration', 0))

            # Convert to milliseconds
            start_ms = math.floor(offset_10k / 10_000)
            end_ms = math.floor((offset_10k + duration_10k) / 10_000)
            word_text = str(word_boundary.get('text', ''))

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

    # Save audio file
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
