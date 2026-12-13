import os
import subprocess
import tempfile
from pathlib import Path
from typing import List, Dict, Any

from src.config import CoursePlan, SceneSpec

def run_ffmpeg(cmd: List[str], description: str = "") -> None:
    """Execute ffmpeg command with error handling."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True,
        )
        print(f"✓ {description}")
    except subprocess.CalledProcessError as e:
        print(f"✗ {description} failed: {e.stderr or e.stdout}")
        raise

ENCODERS: dict[str, list[tuple[str, list[str]]]] = {
    "h264": [
        ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "18", "-pix_fmt", "yuv420p"]),
        ("libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-profile:v", "high", "-pix_fmt", "yuv420p"]),
        ("libopenh264", ["-c:v", "libopenh264", "-b:v", "12M", "-pix_fmt", "yuv420p"]),
    ],
    "av1": [
        ("av1_nvenc", ["-c:v", "av1_nvenc", "-preset", "p4", "-cq", "22", "-pix_fmt", "yuv420p"]),
        ("libsvtav1", ["-c:v", "libsvtav1", "-crf", "18", "-preset", "8", "-pix_fmt", "yuv420p"]),
    ],
}


def _verify_encoder(args: list[str]) -> bool:
    """Verify an encoder actually works on this machine with a 0.1s null encode."""
    try:
        res = subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1:r=30", *args, "-f", "null", "-"],
            capture_output=True,
            timeout=10,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def _pick_h264_encoder(codec: str = "h264") -> list[str]:
    """Pick fastest verified encoder for requested codec ('h264' or 'av1')."""
    try:
        out = subprocess.run(["ffmpeg", "-encoders"], capture_output=True, text=True, check=True).stdout
        for name, flags in ENCODERS.get(codec, ENCODERS["h264"]):
            if name in out and _verify_encoder(flags):
                return flags
        if codec != "h264":
            for name, flags in ENCODERS["h264"]:
                if name in out and _verify_encoder(flags):
                    return flags
    except Exception:
        pass
    return ["-c:v", "mpeg4", "-q:v", "4"]


def _probe_stream_duration_ms(media_path: Path, stream_type: str) -> int:
    """Probe exact duration (ms) of a specific stream ('v' or 'a'), falling back to format duration."""
    try:
        out = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", f"{stream_type}:0",
                "-show_entries", "stream=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(media_path),
            ],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        if out and out != "N/A":
            return max(1000, int(float(out) * 1000))
    except Exception:
        pass
    return _probe_duration_ms(media_path)


def mux_video_audio(video_path: Path, audio_path: Path, output_path: Path, subtitle_path: Path = None) -> None:
    """Mux video and audio at 1920x1080@30fps + AAC with exact matched A/V duration."""
    audio_ms = _probe_duration_ms(audio_path)
    video_ms = _probe_duration_ms(video_path)
    target_sec = audio_ms / 1000.0
    af_filter = f"loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:{target_sec:.3f},asetpts=PTS-STARTPTS"

    # Stream-copy only when video is already within ~1 frame of audio (avoid GOP/trim A/V drift)
    if video_ms >= audio_ms and video_ms - audio_ms <= 40 and video_ms > 0:
        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-i", str(audio_path),
            "-c:v", "copy",
            "-af", af_filter,
            "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "192k",
            "-map", "0:v:0", "-map", "1:a:0",
            "-t", f"{target_sec:.3f}",
            str(output_path),
        ]
        run_ffmpeg(cmd, f"Muxed (copy) {video_path.name} + {audio_path.name}")
        return

    vf_parts = []
    if video_ms < audio_ms:
        diff_sec = (audio_ms - video_ms) / 1000.0
        vf_parts.append(f"tpad=stop_mode=clone:stop_duration={diff_sec:.3f}")
    vf_parts.extend([
        "scale=1920:1080:force_original_aspect_ratio=decrease",
        "pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
        "fps=30",
        f"trim=0:{target_sec:.3f}",
        "setpts=PTS-STARTPTS",
        "format=yuv420p",
    ])
    vf_filter = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-i", str(audio_path),
        "-vf", vf_filter,
        *_pick_h264_encoder(),
        "-af", af_filter,
        "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "192k",
        "-map", "0:v:0", "-map", "1:a:0",
        "-t", f"{target_sec:.3f}",
        str(output_path),
    ]
    run_ffmpeg(cmd, f"Muxed {video_path.name} + {audio_path.name}")


def mux_and_verify_v2(video_path: Path, audio_path: Path, output_path: Path) -> list[str]:
    """Mux a V2 scene with loudnorm and verify 1080p30 + audio streams."""
    from src.qa.v2_qa import verify_rendered_mp4

    mux_video_audio(video_path, audio_path, output_path)
    return verify_rendered_mp4(output_path, expected_width=1920, expected_height=1080, require_audio=True)

def _probe_resolution(video_path: Path) -> tuple[int, int]:
    """Probe (width, height) of the first video stream, defaulting to 1920x1080."""
    try:
        out = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=s=x:p=0", str(video_path),
            ],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        w_s, h_s = out.split("x", 1)
        return int(w_s), int(h_s)
    except Exception:
        return 1920, 1080


def concat_videos(input_paths: List[Path], output_path: Path) -> None:
    """Concatenate videos with smooth 0.35s FFmpeg xfade/acrossfade transitions and zero A/V drift."""
    if len(input_paths) == 1:
        import shutil
        shutil.copy2(input_paths[0], output_path)
        print(f"✓ Copied single clip to {output_path.name}")
        return

    # Batch large lists (e.g. 30+ scenes or 40+ chapters) so xfade filtergraph stays fast & reliable
    batch_size = 10
    if len(input_paths) > batch_size:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_root = Path(tmp_dir)
            intermediates: List[Path] = []
            for b_idx in range(0, len(input_paths), batch_size):
                chunk = input_paths[b_idx : b_idx + batch_size]
                chunk_out = tmp_root / f"batch_{b_idx // batch_size:03d}.mp4"
                concat_videos(chunk, chunk_out)
                intermediates.append(chunk_out)
            concat_videos(intermediates, output_path)
            return

    try:
        # Use min(video_dur, audio_dur) and trim both streams identically so xfade & acrossfade never drift
        durations = [
            min(_probe_stream_duration_ms(p, "v"), _probe_stream_duration_ms(p, "a")) / 1000.0
            for p in input_paths
        ]
        fade = 0.35
        if all(d > fade * 2 for d in durations):
            cmd = ["ffmpeg", "-y"]
            for p in input_paths:
                cmd.extend(["-i", str(p.resolve())])

            target_w, target_h = _probe_resolution(input_paths[0])
            filters = []
            for i, d in enumerate(durations):
                filters.append(
                    f"[{i}:v]fps=30,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
                    f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                    f"settb=AVTB,trim=0:{d:.3f},setpts=PTS-STARTPTS,format=yuv420p[vin{i}]"
                )
                filters.append(
                    f"[{i}:a]atrim=0:{d:.3f},asetpts=PTS-STARTPTS[ain{i}]"
                )

            v_prev = "vin0"
            a_prev = "ain0"
            cum_dur = durations[0]
            transitions = ["smoothleft", "wipeleft", "circleopen", "fade", "slideright"]
            for idx in range(1, len(input_paths)):
                offset = max(0.1, cum_dur - fade)
                v_out = f"v{idx}"
                a_out = f"a{idx}"
                t_name = transitions[(idx - 1) % len(transitions)]
                filters.append(
                    f"[{v_prev}][vin{idx}]xfade=transition={t_name}:duration={fade}:offset={offset:.3f}[{v_out}]"
                )
                filters.append(
                    f"[{a_prev}][ain{idx}]acrossfade=d={fade}[{a_out}]"
                )
                v_prev = v_out
                a_prev = a_out
                cum_dur = offset + durations[idx]

            cmd.extend([
                "-filter_complex", ";".join(filters),
                "-map", f"[{v_prev}]",
                "-map", f"[{a_prev}]",
                *_pick_h264_encoder(),
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "128k",
                str(output_path),
            ])
            run_ffmpeg(cmd, f"Crossfaded {len(input_paths)} videos")
            return
    except Exception as exc:
        print(f"⚠ xfade fallback to concat filter: {exc}")

    # Fallback: use FFmpeg concat filter with per-clip trim so A/V stays locked
    durations = [
        min(_probe_stream_duration_ms(p, "v"), _probe_stream_duration_ms(p, "a")) / 1000.0
        for p in input_paths
    ]
    cmd = ["ffmpeg", "-y"]
    for p in input_paths:
        cmd.extend(["-i", str(p.resolve())])
    target_w, target_h = _probe_resolution(input_paths[0])
    filters = []
    concat_inputs = []
    for i, d in enumerate(durations):
        filters.append(
            f"[{i}:v]fps=30,scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
            f"trim=0:{d:.3f},setpts=PTS-STARTPTS,format=yuv420p[vc{i}]"
        )
        filters.append(f"[{i}:a]atrim=0:{d:.3f},asetpts=PTS-STARTPTS[ac{i}]")
        concat_inputs.append(f"[vc{i}][ac{i}]")
    filters.append(f"{''.join(concat_inputs)}concat=n={len(input_paths)}:v=1:a=1[vout][aout]")
    cmd.extend([
        "-filter_complex", ";".join(filters),
        "-map", "[vout]",
        "-map", "[aout]",
        *_pick_h264_encoder(),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ac", "2", "-ar", "44100", "-b:a", "128k",
        str(output_path),
    ])
    run_ffmpeg(cmd, f"Concatenated (synced) {len(input_paths)} videos")

def _probe_duration_ms(video_path: Path) -> int:
    try:
        out = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return max(1000, int(float(out) * 1000))
    except Exception:
        return 10000


def generate_chapter_metadata(
    chapter_titles: List[str],
    output_path: Path,
    chapter_videos: List[Path] | None = None,
) -> None:
    """Generate valid FFMETADATA1 chapter file."""
    lines = [";FFMETADATA1"]
    cursor_ms = 0
    for idx, title in enumerate(chapter_titles):
        dur_ms = _probe_duration_ms(chapter_videos[idx]) if chapter_videos else 10000
        end_ms = cursor_ms + dur_ms
        lines.extend([
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={cursor_ms}",
            f"END={end_ms}",
            f"title={title}",
        ])
        cursor_ms = end_ms
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def add_chapter_metadata(input_video: Path, metadata_path: Path, output_video: Path) -> None:
    """Add FFMETADATA1 chapter markers to a video file."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_video),
        "-f", "ffmetadata",
        "-i", str(metadata_path),
        "-map_metadata", "1",
        "-c", "copy",
        str(output_video),
    ]
    run_ffmpeg(cmd, f"Added chapter metadata to {output_video.name}")

def compose_course_video(plan: CoursePlan, out_dir: Path) -> Path:
    """Compose course video from scene videos and audio.
    Returns path to final course.mp4
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    chapters_dir = out_dir / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    # Process each chapter
    chapter_videos: List[Path] = []
    chapter_titles: List[str] = []

    for ch in plan.chapters:
        ch_dir = chapters_dir / ch.chapter_id
        ch_dir.mkdir(parents=True, exist_ok=True)
        resolved_pairs: List[tuple[Any, Path, Path]] = []
        hash_parts: List[str] = []
        for scene in ch.scenes:
            if not scene.video_path or not scene.audio_path:
                continue
            video_file = Path(scene.video_path) if Path(scene.video_path).exists() else (out_dir / scene.video_path)
            if not video_file.exists():
                video_file = out_dir.parent / scene.video_path
            audio_file = Path(scene.audio_path) if Path(scene.audio_path).exists() else (out_dir / scene.audio_path)
            if not audio_file.exists():
                audio_file = out_dir.parent / scene.audio_path
            if video_file.is_file() and audio_file.is_file():
                resolved_pairs.append((scene, video_file, audio_file))
                hash_parts.append(
                    f"{scene.scene_id}:{video_file.stat().st_size}:{int(video_file.stat().st_mtime)}:"
                    f"{audio_file.stat().st_size}:{int(audio_file.stat().st_mtime)}"
                )
        if not resolved_pairs:
            continue

        chapter_video = chapters_dir / f"{ch.chapter_id}.mp4"
        chapter_hash_file = chapters_dir / f"{ch.chapter_id}.hash"
        import hashlib
        ch_hash = hashlib.sha256("|".join(hash_parts).encode("utf-8")).hexdigest()
        if chapter_video.is_file() and chapter_video.stat().st_size > 0 and chapter_hash_file.is_file():
            if chapter_hash_file.read_text(encoding="utf-8").strip() == ch_hash:
                print(f"↻ Resumed chapter: {chapter_video.name}")
                chapter_videos.append(chapter_video)
                chapter_titles.append(ch.title)
                continue

        scene_videos: List[Path] = []
        for idx, (scene, video_file, audio_file) in enumerate(resolved_pairs):
            output_scene = ch_dir / f"{idx:03d}_{scene.scene_id}.mp4"
            mux_video_audio(video_file, audio_file, output_scene, scene.subtitle_path)
            scene_videos.append(output_scene)
        concat_videos(scene_videos, chapter_video)
        chapter_hash_file.write_text(ch_hash, encoding="utf-8")
        chapter_videos.append(chapter_video)
        chapter_titles.append(ch.title)

    if not chapter_videos:
        raise RuntimeError("No chapters with video found")

    # Concatenate all chapters into single video
    course_concat = out_dir / "course_no_metadata.mp4"
    concat_videos(chapter_videos, course_concat)

    # Add chapter metadata
    metadata_file = out_dir / "chapter_metadata.txt"
    generate_chapter_metadata(chapter_titles, metadata_file, chapter_videos)
    final_course = out_dir / "course.mp4"
    add_chapter_metadata(course_concat, metadata_file, final_course)

    # Clean up temporary files
    course_concat.unlink(missing_ok=True)
    metadata_file.unlink(missing_ok=True)

    print(f"✓ Generated course video: {final_course}")
    return final_course
