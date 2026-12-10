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
from typing import Optional

import edge_tts

from src.config import CoursePlan, SceneSpec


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


async def _synthesize_scene(
    scene: SceneSpec,
    audio_dir: Path,
    voice: str,
) -> tuple[Optional[Path], Optional[Path], Optional[float]]:
    """
    Synthesize audio for a single scene.
    Returns (audio_path, subtitle_path, duration_sec) or (None, None, None) on failure.
    """
    script_hash = _hash_script(scene.narration_script, voice)
    audio_filename = f"{scene.scene_id}_{script_hash}.mp3"
    srt_filename = f"{scene.scene_id}_{script_hash}.srt"

    audio_path = audio_dir / audio_filename
    srt_path = audio_dir / srt_filename

    # Skip if both files already exist
    if audio_path.exists() and srt_path.exists():
        duration = _get_mp3_duration(audio_path)
        if duration and duration > 0:
            return audio_path, srt_path, duration

    # Generate audio using edge-tts
    try:
        communicate = edge_tts.Communicate(scene.narration_script, voice)
        await communicate.save(str(audio_path))
    except Exception as e:
        print(f"  ✗ Failed to synthesize audio for {scene.scene_id}: {e}")
        return None, None, None

    # Verify audio was created and get duration
    duration = _get_mp3_duration(audio_path)
    if not duration or duration <= 0:
        print(f"  ✗ Could not measure duration for {audio_path}")
        if audio_path.exists():
            audio_path.unlink()
        return None, None, None

    # Generate SRT subtitle
    srt_content = _generate_srt(scene.narration_script, duration)
    try:
        srt_path.write_text(srt_content, encoding="utf-8")
    except Exception as e:
        print(f"  ✗ Failed to write SRT for {scene.scene_id}: {e}")
        return None, None, None

    return audio_path, srt_path, duration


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

    for chapter in plan.chapters:
        for scene in chapter.scenes:
            processed += 1
            print(f"  [{processed}/{total_scenes}] {scene.scene_id}...", end=" ")

            audio_path, srt_path, duration = await _synthesize_scene(scene, audio_dir, voice)

            if audio_path and srt_path and duration:
                # Store relative paths from output_dir
                scene.audio_path = str(audio_path.relative_to(output_dir))
                scene.subtitle_path = str(srt_path.relative_to(output_dir))
                scene.duration_sec = duration
                print(f"✓ ({duration:.1f}s)")
            else:
                print("✗ failed")

    # Overwrite course_plan.json with updated paths and durations
    plan_path = output_dir / plan.project_name / "course_plan.json"
    plan_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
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