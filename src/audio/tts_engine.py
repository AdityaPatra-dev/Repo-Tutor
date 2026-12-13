"""
RepoTutor TTS Engine using edge-tts
-----------------------------------
Generates audio narration and SRT subtitles for each scene in a CoursePlan.
Uses SHA-256 hash of (narration_script, voice) for deterministic caching.
Measures exact MP3 duration via ffprobe.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Optional, Protocol

import edge_tts

from src.config import CoursePlan, SceneSpec


class TTSEngine(Protocol):
    """Unified TTS provider interface for Edge TTS and offline fallbacks (Kokoro/Piper)."""

    async def synthesize_scene(self, text: str, output_path: Path, voice: str = "en-US-AndrewNeural") -> Path: ...


class EdgeTTSEngine:
    """Default Edge TTS provider implementing TTSEngine."""

    async def synthesize_scene(self, text: str, output_path: Path, voice: str = "en-US-AndrewNeural") -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        comm = edge_tts.Communicate(text, voice)
        await comm.save(str(output_path))
        return output_path


def _hash_script(script: str, voice: str) -> str:
    """Generate a deterministic 12-char hash from narration script and voice."""
    content = f"{script}|{voice}"
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def _get_mp3_duration(mp3_path: Path) -> Optional[float]:
    """Get exact duration of MP3 file in seconds using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
        return None


def _generate_srt(narration_script: str, duration_sec: float) -> str:
    """Generate a simple SRT subtitle from narration script and duration."""
    import re

    sentences = re.split(r"(?<=[.!?])\s+", narration_script.strip())
    if not sentences:
        return ""

    srt_lines = []
    time_per_sentence = duration_sec / len(sentences)
    current_time = 0.0

    for i, sentence in enumerate(sentences):
        start = current_time
        end = min(current_time + time_per_sentence, duration_sec)

        def fmt(t: float) -> str:
            hours = int(t // 3600)
            minutes = int((t % 3600) // 60)
            seconds = int(t % 60)
            millis = int((t - int(t)) * 1000)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

        srt_lines.append(str(i + 1))
        srt_lines.append(f"{fmt(start)} --> {fmt(end)}")
        srt_lines.append(sentence)
        srt_lines.append("")  # blank line between entries

        current_time = end

    return "\n".join(srt_lines)


def _split_sentences(text: str) -> list[str]:
    import re
    parts = [s.strip() for s in re.split(r'(?<=[.!?])\s+', text.strip()) if s.strip()]
    return parts or [text.strip()]


def _format_srt_ts(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


async def _synthesize_scene(
    scene: SceneSpec,
    audio_dir: Path,
    voice: str,
) -> tuple[Optional[Path], Optional[Path], Optional[float], list]:
    """
    Synthesize per-sentence audio beats for a scene, concatenate into one MP3,
    and return (audio_path, subtitle_path, total_duration_sec, beats).
    """
    import json
    import tempfile
    from src.config import SceneBeat

    script_hash = _hash_script(scene.narration_script, voice)
    audio_path = audio_dir / f"{scene.scene_id}_{script_hash}.mp3"
    srt_path = audio_dir / f"{scene.scene_id}_{script_hash}.srt"
    beats_path = audio_dir / f"{scene.scene_id}_{script_hash}.beats.json"

    if audio_path.exists() and srt_path.exists() and beats_path.exists():
        duration = _get_mp3_duration(audio_path)
        if duration and duration > 0:
            raw_beats = json.loads(beats_path.read_text(encoding="utf-8"))
            return audio_path, srt_path, duration, [SceneBeat(**b) for b in raw_beats]

    sentences = _split_sentences(scene.narration_script)
    beat_files: list[Path] = []
    beats: list[SceneBeat] = []
    srt_lines: list[str] = []
    cursor = 0.0

    try:
        for idx, sentence in enumerate(sentences, start=1):
            beat_mp3 = audio_dir / f"{scene.scene_id}_{script_hash}_b{idx:02d}.mp3"
            communicate = edge_tts.Communicate(sentence, voice)
            await communicate.save(str(beat_mp3))
            dur = _get_mp3_duration(beat_mp3) or 3.0
            beat_files.append(beat_mp3)
            start_sec = round(cursor, 3)
            end_sec = round(cursor + dur, 3)
            beats.append(
                SceneBeat(
                    beat_id=f"{scene.scene_id}_b{idx:02d}",
                    order=idx,
                    text=sentence,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    duration_sec=round(dur, 3),
                )
            )
            srt_lines.extend([
                str(idx),
                f"{_format_srt_ts(start_sec)} --> {_format_srt_ts(end_sec)}",
                sentence,
                "",
            ])
            cursor = end_sec

        # Concatenate beat MP3s cleanly into final scene MP3
        if len(beat_files) == 1:
            beat_files[0].replace(audio_path)
        else:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as lf:
                for bf in beat_files:
                    lf.write(f"file '{bf.resolve()}'\n")
                list_path = lf.name
            subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", str(audio_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            Path(list_path).unlink(missing_ok=True)
            for bf in beat_files:
                bf.unlink(missing_ok=True)

        total_dur = _get_mp3_duration(audio_path) or cursor
        srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
        beats_path.write_text(json.dumps([b.model_dump() for b in beats], indent=2), encoding="utf-8")
        return audio_path, srt_path, total_dur, beats
    except Exception as e:
        print(f"  ✗ Failed to synthesize audio for {scene.scene_id}: {e}")
        return None, None, None, []


async def synthesize_course_audio(
    plan: CoursePlan,
    output_dir: Path,
    voice: str = "en-US-AndrewNeural",
) -> CoursePlan:
    """
    Generate audio and subtitles for all scenes in the course plan.

    Args:
        plan: CoursePlan with scenes containing narration_script
        output_dir: Base output directory (e.g., Path("output"))
        voice: edge-tts voice identifier (default: en-US-AndrewNeural)

    Returns:
        Updated CoursePlan with audio_path, subtitle_path, and duration_sec populated.
        Also overwrites output/<project_name>/course_plan.json with updated data.
    """
    audio_dir = output_dir / plan.project_name / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    print(f"Synthesizing audio for {plan.project_name} using voice: {voice}")
    print(f"Audio output directory: {audio_dir}")

    total_scenes = sum(len(ch.scenes) for ch in plan.chapters)
    processed = 0

    import os
    plan_path = output_dir / plan.project_name / "course_plan.json"

    def _save_plan_atomic() -> None:
        tmp_path = plan_path.with_suffix(".json.tmp")
        tmp_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp_path, plan_path)

    dirty = False
    try:
        for chapter in plan.chapters:
            for scene in chapter.scenes:
                processed += 1
                print(f"  [{processed}/{total_scenes}] {scene.scene_id}...", end=" ")

                audio_path, srt_path, duration, beats = await _synthesize_scene(scene, audio_dir, voice)

                if audio_path and srt_path and duration:
                    # Store relative paths from output_dir
                    scene.audio_path = str(audio_path.relative_to(output_dir))
                    scene.subtitle_path = str(srt_path.relative_to(output_dir))
                    scene.duration_sec = duration
                    scene.beats = beats
                    dirty = True
                    print(f"✓ ({duration:.1f}s, {len(beats)} beats)")
                else:
                    print("✗ failed")

                if dirty and processed % 10 == 0:
                    _save_plan_atomic()
                    dirty = False
    finally:
        if dirty or not plan_path.exists():
            _save_plan_atomic()

    print(f"\nUpdated course plan saved to: {plan_path}")

    return plan


def main():
    """CLI entry point: python -m src.audio.tts_engine <course_plan.json> [voice]"""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m src.audio.tts_engine <course_plan.json> [voice]")
        print("Example: python -m src.audio.tts_engine output/pocketflow-tutorial/course_plan.json")
        sys.exit(1)

    plan_path = Path(sys.argv[1])
    voice = sys.argv[2] if len(sys.argv) > 2 else "en-US-AndrewNeural"

    if not plan_path.exists():
        print(f"Error: Course plan not found at {plan_path}")
        sys.exit(1)

    # Load the course plan
    plan = CoursePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))

    # Determine output_dir from plan_path (parent of project_name directory)
    output_dir = plan_path.parent.parent

    # Run synthesis
    asyncio.run(synthesize_course_audio(plan, output_dir, voice))

    # Verify results
    print("\n--- Verification ---")
    all_ok = True
    for chapter in plan.chapters:
        for scene in chapter.scenes:
            if scene.audio_path and scene.subtitle_path and scene.duration_sec:
                audio_full = output_dir / scene.audio_path
                srt_full = output_dir / scene.subtitle_path
                if audio_full.exists() and srt_full.exists() and scene.duration_sec > 0:
                    print(f"  ✓ {scene.scene_id}: {scene.duration_sec:.1f}s")
                else:
                    print(f"  ✗ {scene.scene_id}: missing files or zero duration")
                    all_ok = False
            else:
                print(f"  ✗ {scene.scene_id}: missing audio_path/subtitle_path/duration")
                all_ok = False

    if all_ok:
        print("\nAll scenes synthesized successfully!")
    else:
        print("\nSome scenes failed. Check output above.")
        sys.exit(1)


if __name__ == "__main__":
    main()