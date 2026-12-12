# RepoTutor — Unified Architecture, Limitations Audit & Quality-First Roadmap

> **Goal:** Produce deeply accurate, visually expressive, never-static educational engineering videos (3Blue1Brown-grade clarity adapted for real codebases) on **low-end laptops, high-end workstations, and optional cloud/Kaggle workers**, using **any LLM provider**.

---

## 1. Current State (Verified in Codebase)

| Layer | What Works Today | Key Files |
| :--- | :--- | :--- |
| **Repo Ingestion & Graph** | Clones GitHub URLs or reads local repos, detects tech stack & GitHub language %, builds NetworkX + Tree-sitter symbol/dependency graph (Python & TypeScript/JS) | [repo_fetcher.py](src/ingest/repo_fetcher.py), [code_graph.py](src/ingest/code_graph.py) |
| **Curriculum Planning** | Default 4-chapter planner + `--full-course` file-by-file planner (chunks files into 75-line scenes, up to 40 files) | [planner.py](src/curriculum/planner.py) |
| **Animation IR & Co-Design** | Schema-validated `AnimationDirectionV2` IR; `codesign_scene_async` co-designs narration + matched visuals; `LLMClient` supports ordered `LLM_FALLBACK_MODELS` | [v2_schema.py](src/curriculum/v2_schema.py), [v2_storyboarder.py](src/curriculum/v2_storyboarder.py), [client.py](src/llm/client.py) |
| **Frame-Exact Audio Sync** | `synthesize_segmented_audio` generates per-segment Edge TTS WAVs, measures exact `[startFrame, endFrame]` windows + `WordTiming` | [word_sync.py](src/audio/word_sync.py) |
| **Remotion V2 Renderer** | `RepoIntroScene` (GitHub card, spoken-triggered tech icons, language % bar, accordion tree), `ArchFlowScene`, `ExecutionTraceScene` (smooth vertical scroll >18 lines), `SequenceFlowScene`, `MagicCodeScene`, `MemoryStateScene` | [remotion_bridge.py](src/renderers/remotion_bridge.py), [ExecutionTraceScene.tsx](remotion/src/primitives/ExecutionTraceScene.tsx) |
| **QA & Composition** | `audit_direction` JSON/temporal QA; `fps=30,settb=AVTB,format=yuv420p` normalized `xfade`; lossless `-c:v copy` muxing; `--resume` per-scene checkpoints | [v2_qa.py](src/qa/v2_qa.py), [video_composer.py](src/composer/video_composer.py), [cli.py](src/cli.py) |
| **Cross-Platform Studio GUI** | Zero-dependency Python HTTP studio (`Windows`, `Linux`, `macOS`) with live phase stepper, `.env` editor, `/models` fetcher, and HTTP Range video player | [gui.py](src/gui.py), [gui_ui.html](src/gui_ui.html), [launch_gui.bat](launch_gui.bat), [launch_gui.sh](launch_gui.sh), [launch_gui.command](launch_gui.command) |

---

## 2. Brutal Audit of Current Limitations

### A. Visual Storytelling & Educational Depth (Highest Impact)
1. **Sentence-level stillness (8–12s per step):** `synthesize_segmented_audio` triggers one `ExecutionStepV2` or `ArchStepV2` per spoken sentence. During a 10s explanation, highlights sit frozen until the next sentence.
2. **File-by-file instead of Feature Journeys:** `--full-course` tours files sequentially, rather than tracing an end-to-end user action across files (*UI click → API route → queue → worker → storage*).
3. **Limited visual vocabulary for long courses:** Repeating the 2-column `ExecutionTraceScene` 40+ times in a 1–2h course becomes monotonous; lacks **live terminal replay**, **before/after diff evolution**, and **simulated UI/packet flows**.
4. **No runtime execution capture:** All scenes are `static_inference` rather than capturing real variable values, payloads, and timings from running tests/examples.
5. **Fallback word-boundary stalls:** When `codesign_scene_async` skips/fails, word-boundary cues can fire early and leave the last node static for 20+ seconds.
6. **Code slicing caps:** `_extract_code` truncates lines at 76 columns and chunks at 80 lines.

### B. Rendering, Caching & Encoding
7. **4K CRF 8 hardcoded as default:** [remotion_bridge.py](src/renderers/remotion_bridge.py#L123-L126) hardcodes `--scale=2 --crf=8` (`~1.5–2x` real-time on CPU) with no `--quality` preview/fast mode.
8. **Per-scene Remotion cold starts & hardcoded 300s timeout:** Every scene invokes `npx remotion render` from scratch with `timeout=300` and no retry loop in `render_v2_direction`.
9. **Codec mixing in encoder fallback & `-c copy` concat:** `libsvtav1` (AV1) and `libopenh264` (H.264) should not share a single untyped fallback chain, and the `xfade` fallback in `video_composer.py` still uses `-c copy`.
10. **No chapter-level content-hash caching:** Scene resume checks JSON props, but chapter/course composition has no content-hash cache (`scene_data + audio_hash + component_version + render_settings`).

### C. Intelligence, QA & Audio
11. **Tree-sitter limited to Python & TypeScript/JS:** Rust/Go/Java/C++ rely on heuristics rather than language adapters/LSP symbol indexing.
12. **JSON-only QA misses pixel clipping:** `audit_direction` cannot catch visual overflows (e.g., `number | nul`), overlaps, or contrast issues.
13. **Internet-only TTS (`edge-tts`):** No offline TTS provider abstraction (Kokoro/Piper) for offline runs or rate-limited batch jobs.
14. **GUI couples to local subprocesses:** `JobManager` should stay decoupled from rendering backends so local or remote workers can execute jobs identically.

---

## 3. Quality-First Roadmap (Prioritized)

The core principle: **do not optimize infrastructure before upgrading visual storytelling.** The LLM decides *what happens* semantically; the deterministic animation engine decides *how it animates* smoothly every second.

| Priority | Initiative | Implementation |
| :---: | :--- | :--- |
| **P0** | **Timeline Sub-Events on `AnimationDirectionV2`** | Extend our existing IR (`v2_schema.py`) with `events[]` anchored to `WordTiming` timestamps inside each segment (e.g., `0.0s show_request` → `1.2s packet_to_api` → `2.7s highlight_line` → `4.5s queue_push`). Eliminates 10s static holds. |
| **P0** | **Feature Journey Planner** | Add a `CodeGraph` call-path pass (`entry_point → handler → worker → storage`) that builds cross-file `sequence_flow` + `execution_trace` chapters, keeping `--full-course` as the deep-dive companion mode. |
| **P0** | **Richer Visual Primitives** | Add `TerminalDemoScene` (animated CLI + stdout), `DiffEvolutionScene` (before/after code), and animated queue/packet primitives in `remotion/src/primitives/`. |
| **P1** | **Quality Profiles & Preview Workflow (`--quality`)** | Add `preview` (`720p`, fast iteration), `balanced` (`1080p --scale=1 --crf=14`, **new default**), and `studio` (`4K --scale=2 --crf=8`, final export). Scale Remotion timeout dynamically by `durationFrames` and add retry in `render_v2_direction`. |
| **P1** | **Bundle Once + Measured `--concurrency`** | Run `npx remotion bundle` once per course and reuse the bundle across scenes using Remotion's native `--concurrency` (benchmarked at `1, 2, 4, 6` instead of spawning 4 separate Chromium/Node processes). |
| **P1** | **Content-Hash Caching & Safe Codec Chains** | Cache scenes/chapters by content hash (`scene_data + audio_hash + component_version + render_settings`). Separate `ENCODERS["h264"]` (`h264_nvenc`, `libx264`, `libopenh264`) from `ENCODERS["av1"]` (`av1_nvenc`, `libsvtav1`), verified with a short test encode, and encode final output once where practical. |
| **P1** | **3-Layer Visual QA** | (1) DOM bounding-box/overlap/overflow check inside Remotion, (2) sampled keyframe PNG QA (plus optional VLM review), (3) FFprobe stream/audio/black-frame verification. |
| **P2** | **Runtime Tracing Sandbox** | Optionally run repo tests/sample scripts in an isolated sandbox to promote scenes from `static_inference` to `observed` provenance with real variable values. |
| **P2** | **Polyglot Language Adapters & TTS Abstraction** | Add Python/TS adapters first, then Rust/Go/Java via Tree-sitter + LSP/SCIP symbol indexing; wrap Edge TTS, Kokoro, and Piper behind a normalized `TTSEngine` interface. |

---

## 4. Milestone 1 — Vertical Slice Quality Gate

Before scaling to 2-hour courses, validate every visual/compiler upgrade on **one 3–5 minute video** for a small repo against 5 criteria (watching the full video, not just single frames):
1. **Technical correctness:** Explains what the real code actually does.
2. **Educational clarity:** A newcomer understands the architecture and flow.
3. **Visual quality:** Animations communicate data movement and state, not static boxes.
4. **Temporal quality:** Meaningful visual motion happens continuously throughout narration.
5. **Consistency:** Scenes feel like one cohesive, professionally produced video.

---

## 5. Hardware-Tier Scaling (Low-End vs. High-End Devices)

| Profile | Target Hardware | Resolution & Render | Encoder & Concurrency |
| :--- | :--- | :--- | :--- |
| **`preview`** | Any machine (rapid iteration) | `1280x720` (`--crf=18`) | Fastest available H.264, `concurrency=2` |
| **`balanced` (Default)** | Low/mid-range laptops (8–16 GB RAM, CPU) | `1920x1080` (`--scale=1 --crf=14`) | `libx264 veryfast` or `libopenh264`, benchmarked `--concurrency`, `--resume` |
| **`studio`** | Workstations (32+ GB RAM, multi-core + NVIDIA GPU) | `3840x2160` (`--scale=2 --crf=8`) | `h264_nvenc` (verified via test encode), bundled Remotion + optimal `--concurrency` |

> **Important:** NVIDIA GPUs accelerate `h264_nvenc` video encoding, **not** Remotion's Chromium DOM/CSS layout work (which is CPU-bound). Always benchmark `--concurrency` (`1, 2, 4, 6`) on the target machine.

---

## 6. Kaggle & Remote Worker Support (Optional Backend)

Kaggle Notebooks provide **4 CPU cores, ~29 GB RAM, `T4 x2` GPUs** (note: P100 is retired), and a **12-hour session limit**.

- **Recommended Hybrid Architecture (Portable Render Package):**
  1. **Local Machine:** Run Ingestion, LLM Planning/Co-Design (using your local `FreeLlmApi` or any API key), Edge TTS, and `preview` checks (~3–4 min).
  2. **Portable `render_package/`:** Export `manifest.json`, `course_plan.json`, `audio/`, `assets/`, `remotion_bundle/`, and `checksums.json` — **with zero API keys or secrets included**.
  3. **Kaggle / Cloud Worker:** Install pinned `ffmpeg` + Node + Chromium libs, render scenes from the pre-built bundle, encode with verified `h264_nvenc` / `libx264`, and return `course.mp4`.
- **100% Cloud on Kaggle:** Enable **Internet = ON**, add your cloud LLM key in **Kaggle Secrets**, install system deps (`ffmpeg`, `nodejs`, Chromium libs), and run `python -m src.cli <repo_url> --quality balanced`.

---

## 7. Universal BYO-API-Key Setup (No `FreeLlmApi` Required)

Because [src/llm/client.py](src/llm/client.py) uses `litellm`, anyone can run RepoTutor with any provider via `.env` or the **RepoTutor Studio GUI → LLM Settings**:

| Provider | `LLM_BASE_URL` | `LLM_MODEL` | `LLM_FALLBACK_MODELS` (Optional) | `LLM_API_KEY` |
| :--- | :--- | :--- | :--- | :--- |
| **Google Gemini** | *(blank)* | `gemini/gemini-2.5-flash` | `gemini/gemini-2.5-pro` | Google AI Studio key |
| **OpenAI** | *(blank)* | `gpt-4o-mini` | `gpt-4.1` | `sk-...` |
| **Anthropic** | *(blank)* | `anthropic/claude-sonnet-4-5` | `anthropic/claude-haiku-4-5` | `sk-ant-...` |
| **OpenRouter** | `https://openrouter.ai/api/v1` | `openrouter/anthropic/claude-sonnet-4-5` | `openrouter/qwen/qwen3-coder` | `sk-or-...` |
| **Groq** | `https://api.groq.com/openai/v1` | `groq/llama-3.3-70b-versatile` | `groq/llama-3.1-8b-instant` | `gsk_...` |
| **Ollama (Offline)** | `http://127.0.0.1:11434/v1` | `openai/qwen2.5-coder:14b` | `openai/llama3.1:8b` | `ollama` |
| **FreeLlmApi (Local)** | `http://127.0.0.1:31415/v1` | `openai/claude-sonnet-4-5` | `openai/claude-opus-4-5,openai/qwen3-coder-480b-a35b-instruct` | `freellmapi-...` |

**No API key at all?** Run `--no-llm` (or tick **Deterministic (No LLM)** in the GUI) for offline, evidence-grounded generation.
