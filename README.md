# RepoTutor

**Turn any GitHub repository into a guided, narrated, animated learning course.**

RepoTutor combines deterministic static analysis (Tree-sitter + NetworkX PageRank), LLM curriculum planning, just-in-time prerequisite primers, **Manim** conceptual/architecture animations, **Remotion** code-editor walkthroughs, **Edge TTS** narration, and an offline **HTML companion guide**.

---

## Architecture (Salvaged & Connected)

1. **Deterministic Ingestion (`src/ingest/`)** — Clones a repo (or reads a local path), pins to `git rev-parse HEAD`, excludes secrets/binaries, and runs Tree-sitter + NetworkX `MultiDiGraph` + PageRank (from [`codegraph`](https://github.com/tarunms7/codegraph) & [`PocketFlow-Tutorial-Codebase-Knowledge`](https://github.com/The-Pocket/PocketFlow-Tutorial-Codebase-Knowledge)).
2. **Curriculum & Evidence Validation (`src/curriculum/`)** — Orders conceptual chapters, injects 60–90s just-in-time tech-stack primers, adds a "How to Contribute" finale (from [`armory/repo-tutor`](https://github.com/Mathews-Tom/armory)), and deterministically verifies every file path, line range, and symbol against the pinned commit.
3. **Narration & Timing Sync (`src/audio/`)** — Generates cached `edge-tts` `.mp3` + `.srt` subtitles and measures exact `duration_sec` via `ffprobe`.
4. **Dual Video Renderers (`src/renderers/`, `remotion/`)** —
   - **Manim Engine** (inspired by [`Code2Video`](https://github.com/showlab/Code2Video)): Planner → Coder (auto-fix loop) → VLM/bounding-box layout check for ZacharyLLM-style architecture & concept animations.
   - **Remotion Bridge** (inspired by [`repo2video`](https://github.com/kuncevichandrew2/repo2video)): Shiki syntax-highlighted code walkthroughs, folder trees, and contributor terminal scenes.
5. **Composer & Offline Companion (`src/composer/`)** — Normalizes/pads video to match audio, attaches `FFMETADATA1` chapters into `course.mp4`, and builds a self-contained `companion_site/index.html`.

---

## Prerequisites

- Python 3.11+
- Node.js 20+ & `npm`
- `ffmpeg` / `ffprobe`
- `manim` (installed inside `.venv`) + Cairo/Pango/LaTeX system libraries

---

## Quick Start

```bash
# 1. Create virtualenv & install Python dependencies
python3 -m venv .venv
.venv/bin/pip install -r <(python3 -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))")
.venv/bin/pip install manim edge-tts

# 2. Install Remotion dependencies
cd remotion && npm install && cd ..

# 3. Configure your LLM API (OpenAI-compatible / FreeLLM / Groq / OpenRouter / Ollama)
cp .env.example .env
# Edit .env with LLM_BASE_URL, LLM_API_KEY, LLM_MODEL (e.g., openai/auto)

# 4. Generate a course
.venv/bin/python -m src.cli https://github.com/The-Pocket/PocketFlow --max-chapters 4 --skip-vlm
```

Outputs are written to `output/<project_name>/`:
- `course.mp4` (with chapter markers)
- `chapters/` (per-chapter MP4s)
- `companion_site/index.html` (offline companion guide)
- `knowledge_base.json` & `course_plan.json`
