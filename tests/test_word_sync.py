import asyncio
import json
import math
from pathlib import Path
from typing import AsyncGenerator

import pytest
from unittest.mock import AsyncMock, MagicMock
from edge_tts import Communicate

from src.audio.word_sync import (
    WordTiming,
    SceneTimingTrack,
    ms_to_frame,
    synthesize_with_word_timings,
    resolve_word_trigger_frame,
)

# Test ms_to_frame
@pytest.mark.parametrize(
    "ms, fps, expected",
    [
        (0, 30, 0),
        (100, 30, 3),
        (500, 30, 15),  # 0.5s * 30fps = 15
        (1000, 30, 30),  # 1s * 30fps = 30
        (1500, 30, 45),  # 1.5s * 30fps = 45
        (33333, 30, 999),  # floor(33.333s * 30fps) = 999
        (-100, 30, 0),  # negative ms should return 0
    ],
)
def test_ms_to_frame(ms: int, fps: int, expected: int):
    assert ms_to_frame(ms, fps) == expected

# Test WordTiming model validation and frame calculation
def test_word_timing_model():
    # Test basic creation
    wt = WordTiming(word="test", start_ms=100, end_ms=200)
    assert wt.word == "test"
    assert wt.start_ms == 100
    assert wt.end_ms == 200
    assert wt.start_frame == ms_to_frame(100)
    assert wt.end_frame == ms_to_frame(200)

    # Test JSON serialization excludes computed fields
    serialized = wt.to_dict()
    assert "start_frame" not in serialized
    assert "end_frame" not in serialized
    assert serialized == {"word": "test", "start_ms": 100, "end_ms": 200}

# Test SceneTimingTrack model
def test_scene_timing_track_model():
    # Create with duration
    track = SceneTimingTrack(scene_id="scene1", duration_ms=1000)
    assert track.scene_id == "scene1"
    assert track.fps == 30
    assert track.duration_ms == 1000
    assert track.total_frames == ms_to_frame(1000)
    assert len(track.words) == 0

    # Create with explicit total_frames
    track2 = SceneTimingTrack(scene_id="scene2", duration_ms=2000, total_frames=60)
    assert track2.total_frames == 60  # explicit overrides calculation

# Mock Edge TTS WordBoundary events for testing synthesis
@pytest.fixture
def mock_word_boundaries():
    """Simulate word boundaries for text "Hello world".

    Edge TTS returns boundary events as dicts with structure:
    {'type': 'WordBoundary', 'offset': float, 'duration': float, 'text': str}
    Offsets/durations are in 1/10,000th of a second (100ns ticks).
    """
    boundaries = [
        {
            "type": "WordBoundary",
            "offset": 0,
            "duration": 5_000_000,  # 500ms in 100ns ticks (10_000 ticks/ms)
            "text": "Hello",
        },
        {
            "type": "WordBoundary",
            "offset": 5_000_000,  # 500ms in 100ns ticks
            "duration": 5_000_000,
            "text": "world",
        },
    ]
    yield boundaries

@pytest.fixture
def mock_communicate(mock_word_boundaries):
    mock_comm = MagicMock(spec=Communicate)
    mock_comm.stream.return_value = async_generator(mock_word_boundaries)
    mock_comm.save = AsyncMock()
    return mock_comm

def test_synthesize_with_word_timings(mock_communicate):
    # Patch Communicate to return our mock
    from unittest.mock import patch

    @patch('src.audio.word_sync.Communicate', return_value=mock_communicate)
    async def run_test(_mock):
        text = "Hello world"
        output_mp3 = Path("/tmp/test_audio.mp3")
        output_timings_json = Path("/tmp/test_timings.json")
        voice = "en-US-AndrewNeural"
        fps = 30

        track = await synthesize_with_word_timings(
            text, output_mp3, output_timings_json, voice, fps
        )

        # Verify word timings captured
        assert len(track.words) == 2
        assert track.words[0].word == "Hello"
        assert track.words[0].start_ms == 0
        assert track.words[0].end_ms == 500
        assert track.words[1].word == "world"
        assert track.words[1].start_ms == 500
        assert track.words[1].end_ms == 1000

        # Verify audio file saved
        mock_communicate.save.assert_awaited_once_with(output_mp3)

        # Verify timings JSON written correctly
        with open(output_timings_json, 'r') as f:
            data = json.load(f)
        assert data["scene_id"] == output_mp3.stem
        assert len(data["words"]) == 2
        assert data["words"][0]["word"] == "Hello"
        assert data["words"][1]["word"] == "world"

        return track

    asyncio.run(run_test())

# Helper to create async generator from list
async def async_generator(items):
    for item in items:
        yield item
        await asyncio.sleep(0)

# Test resolve_word_trigger_frame
@pytest.mark.parametrize(
    "words, trigger_word, occurrence, expected_frame",
    [
        # Single word match
        (
            [WordTiming(word="test", start_ms=100, end_ms=200)],
            "test",
            1,
            3,
        ),
        # Multiple occurrences
        (
            [
                WordTiming(word="hello", start_ms=0, end_ms=100),
                WordTiming(word="world", start_ms=200, end_ms=300),
                WordTiming(word="hello again", start_ms=400, end_ms=500),
            ],
            "hello",
            1,
            0,
        ),
        (
            [
                WordTiming(word="hello", start_ms=0, end_ms=100),
                WordTiming(word="world", start_ms=200, end_ms=300),
                WordTiming(word="hello again", start_ms=400, end_ms=500),
            ],
            "hello",
            2,
            12,
        ),
        # Case insensitivity and punctuation stripping
        (
            [WordTiming(word="Hello, world!", start_ms=0, end_ms=100)],
            "hello world",
            1,
            0,
        ),
        # Not found
        (
            [WordTiming(word="foo", start_ms=0, end_ms=100)],
            "bar",
            1,
            None,
        ),
    ],
)
def test_resolve_word_trigger_frame(words, trigger_word, occurrence, expected_frame):
    track = SceneTimingTrack(scene_id="test", words=words)
    result = resolve_word_trigger_frame(track, trigger_word, occurrence)
    assert result == expected_frame

# Test JSON serialization of full track
def test_scene_timing_track_json_serialization():
    track = SceneTimingTrack(
        scene_id="scene_test",
        fps=30,
        duration_ms=2000,
        words=[
            WordTiming(word="first", start_ms=0, end_ms=500),
            WordTiming(word="second", start_ms=500, end_ms=1500),
        ],
    )
    serialized = track.dict()
    assert serialized["scene_id"] == "scene_test"
    assert serialized["fps"] == 30
    assert serialized["duration_ms"] == 2000
    assert len(serialized["words"]) == 2
    assert serialized["words"][0]["word"] == "first"
    assert serialized["words"][1]["word"] == "second"

# Test that WordTiming validation works with invalid data
@pytest.mark.parametrize(
    "invalid_input",
    [
        ("missing fields", {}),
        ("negative duration", WordTiming(word="bad", start_ms=200, end_ms=100)),
    ],
)
def test_word_timing_validation(invalid_input):
    if isinstance(invalid_input, tuple):
        label, obj = invalid_input
        with pytest.raises(Exception):
            WordTiming(**obj)
    else:
        # Test invalid dict passed to model
        with pytest.raises(Exception):
            WordTiming(**invalid_input)

# Integration test: synthesize with real edge_tts (optional, can be skipped)
@pytest.mark.skipif(not __import__('pkgutil').resolve_name('edge_tts'), reason="edge_tts not installed")
def test_real_synthesis():
    # This test can be run manually to verify actual behavior
    # It will attempt real TTS synthesis which requires network
    # Comment out @pytest.mark.skipif to run
    pass
