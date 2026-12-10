# RepoTutor — Initial Implementation Plan (Salvage & Connect)

> **Goal:** Build RepoTutor by salvaging and connecting proven open-source components rather than rewriting from scratch, targeting **ZacharyLLM-style** long-form animated technical explainers (3Blue1Brown/Manim conceptual & architecture animations + crisp code-editor walkthroughs + synchronized narration + offline companion guide).
>
> **Designed for:** Step-by-step execution by **Claude Code** (compatible with free/open LLM APIs via OpenAI/Anthropic-compatible endpoints).

---

## 1. Complete Salvage Map (5 Repositories)

We salvage only the strongest, battle-tested layer from each repository:

| Layer | Source Repository | What to Salvage | Why |
| :--- | :--- | :--- | :--- |
| **1. Deterministic Code Graph** | [`tarunms7/codegraph`](https://github.com/tarunms7/codegraph) | Tree-sitter AST parser + NetworkX `MultiDiGraph` + PageRank importance scoring | Replaces pure-LLM guessing with deterministic, commit-pinned symbol, import, and call graphs. |
| **2. Repo-to-Curriculum Pipeline** | [`The-Pocket/PocketFlow-Tutorial-Codebase-Knowledge`](https://github.com/The-Pocket/PocketFlow-Tutorial-Codebase-Knowledge) | 6-node workflow (`FetchRepo` → `IdentifyAbstractions` → `AnalyzeRelationships` → `DetermineOrder` → `WriteChapters` → `CombineTutorial`) | Proven map-reduce curriculum planner that orders concepts for beginners. |
| **3. Evidence Grounding & Companion Site** | [`Mathews-Tom/armory`](https://github.com/Mathews-Tom/armory) (`repo-tutor` skill) | Evidence-grounding prompt rules (real file paths, entry points, setup/test commands, "how to contribute") + multipage offline HTML guide generator | Ensures practical contributor onboarding and produces a navigable companion website. |
| **4. Conceptual & Architecture Animation** | [`showlab/Code2Video`](https://github.com/showlab/Code2Video) | Tri-agent **Planner → Coder (scope-guided auto-fix) → VLM Critic (occupancy-aware layout refinement)** using **Manim** | Produces ZacharyLLM/3Blue1Brown-style animations and automatically catches/fixes overlapping text or broken Manim renders. |
| **5. Code-Editor Video, TTS & Composition** | [`kuncevichandrew2/repo2video`](https://github.com/kuncevichandrew2/repo2video) | **Remotion + Shiki** code-walkthrough templates, **Edge TTS** (free) narration pipeline, and **FFmpeg** composition scripts | Manim is great for concepts/diagrams, while Remotion + Shiki is far cleaner and faster for scrolling, zooming, and highlighting real source files. |

---

## 2. Target Project Structure

```text
Repo-Tutor/
├── repotutor_idea.md          # Product vision & design principles
├── IMPLEMENTATION_PLAN.md     # This execution plan
├── pyproject.toml             # Python dependencies (FastAPI, Pydantic, tree-sitter, networkx, manim, edge-tts, litellm)
├── .env.example               # Free LLM / VLM / TTS API configuration
├── third_party/               # Cloned upstream repos (gitignored or shallow-cloned for reference/extraction)
│   ├── codegraph/
│   ├── pocketflow-tutorial/
│   ├── armory/
│   ├── Code2Video/
│   └── repo2video/
├── src/
│   ├── config.py              # Central settings + Pydantic schemas (Course, Chapter, Scene, EvidenceRef)
│   ├── llm/
│   │   └── client.py          # Provider-agnostic LLM + VLM wrapper (supports Free APIs: Gemini, Groq, OpenRouter, Ollama, etc.)
│   ├── ingest/
│   │   ├── repo_fetcher.py    # Salvaged from PocketFlow FetchRepo + git commit pinning
│   │   └── code_graph.py      # Salvaged from codegraph (Tree-sitter + NetworkX + PageRank)
│   ├── curriculum/
│   │   ├── planner.py         # Salvaged PocketFlow nodes + Just-in-Time Prerequisite Injector
│   │   ├── grounding.py       # Salvaged repo-tutor prompts + "How to Contribute" generator
│   │   └── validator.py       # Deterministic Pydantic check: verifies paths, line ranges, & symbols against pinned commit
│   ├── audio/
│   │   └── tts_engine.py      # Salvaged Edge TTS from repo2video + exact duration_sec measurement
│   ├── renderers/
│   │   ├── manim_engine/      # Salvaged Code2Video (Planner -> Coder -> Critic) constrained by audio duration_sec
│   │   └── remotion_bridge.py # Serializes code-walkthrough scenes to Remotion props JSON & invokes render
│   ├── composer/
│   │   ├── video_composer.py  # FFmpeg: stitches Manim + Remotion clips + TTS audio + chapter markers
│   │   └── html_companion.py  # Salvaged repo-tutor multipage offline HTML guide generator
│   └── cli.py                 # Single CLI entrypoint: `repotutor generate <github_url>`
├── remotion/                  # Salvaged Remotion + Shiki project from repo2video (code editor, folder tree, title cards)
└── output/                    # Generated courses (course.mp4, chapters/, companion_site/, knowledge_base.json)
```

---

## 3. Unified Data Contract (`src/config.py`)

Everything connects through one strict Pydantic schema so salvaged components don't couple directly to each other:

1. **`RepoKnowledgeBase`**: `repo_url`, `commit_sha`, `project_name`, `tech_stack[]`, `entry_points[]`, `files[]`, `graph_summary` (from `codegraph` + `FetchRepo`).
2. **`CoursePlan`**: `title`, `target_learner`, `chapters[]` (from `PocketFlow` + Prerequisite Injector).
3. **`SceneSpec`**:
   - `scene_id`, `chapter_id`, `title`, `learning_objective`
   - `renderer`: `"manim"` (concepts, architecture, data-flow) | `"remotion_code"` (actual code walkthrough, folder tree, terminal/setup)
   - `narration_script`: text to speak
   - `duration_sec`: populated after TTS generation
   - `evidence`: `list[{file_path, start_line, end_line, symbol_name, verified_static: bool}]`
   - `visual_brief`: structured prompt/props for `Code2Video` or `Remotion`

---

## 4. Phased Execution Plan for Claude Code

### Phase 1 — Workspace Setup & Salvage Checkout
**Tasks:**
1. Create `pyproject.toml`, `.env.example`, and the `src/` directory skeleton.
2. Shallow-clone the 5 upstream repos into `third_party/` (add `third_party/` and `output/` to `.gitignore`).
3. Verify system prerequisites are available or documented: Python 3.11+, Node.js 20+, `ffmpeg`, `manim` (Cairo/TeXLive or Docker/uv), `edge-tts`.
4. Build `src/llm/client.py` using `litellm` (or `openai` SDK) so any free OpenAI/Anthropic/Gemini/Groq/OpenRouter/Ollama endpoint works via `.env` (`LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, plus optional `VLM_MODEL`).

**Verification:**
- `python -c "import src.llm.client"` succeeds and a 1-line smoke test completes against the configured free LLM API.

---

### Phase 2 — Deterministic Ingestion & Code Graph (`src/ingest/`)
**Tasks:**
1. Salvage `FetchRepo` logic from `third_party/pocketflow-tutorial` into `src/ingest/repo_fetcher.py`. Add `git rev-parse HEAD` so analysis is **pinned to a specific commit SHA** and secrets/`.env`/binaries are excluded.
2. Salvage Tree-sitter + NetworkX + PageRank logic from `third_party/codegraph` into `src/ingest/code_graph.py`.
3. Combine both into a single function `build_knowledge_base(repo_url_or_path) -> RepoKnowledgeBase` that saves `output/<repo>/knowledge_base.json`.

**Verification:**
- Run ingestion on a small public Python/TS repo (e.g., `The-Pocket/PocketFlow` itself) and confirm `knowledge_base.json` contains real file paths, top PageRank symbols, and `commit_sha`.

---

### Phase 3 — Curriculum, Prerequisite Injection & Evidence Validation (`src/curriculum/`)
**Tasks:**
1. Adapt `IdentifyAbstractions`, `AnalyzeRelationships` (fed with real `code_graph` edges instead of blind guessing), `DetermineOrder`, and `WriteChapters` from `third_party/pocketflow-tutorial` into `src/curriculum/planner.py`.
2. **Add Just-in-Time Prerequisite Injector:** Before chapters that use unfamiliar frameworks/libraries (detected in `tech_stack` + imports), insert a concise 60–90s `manim` primer scene explaining *only* the subset of that tech needed for this repo.
3. **Salvage `repo-tutor` grounding (`third_party/armory`):** Incorporate its rules for entry points, setup/run/test commands, and a final **"How to Contribute"** chapter (`src/curriculum/grounding.py`).
4. **Build `src/curriculum/validator.py`:** Deterministically check every `SceneSpec.evidence` item against the pinned commit on disk (file exists, `start_line..end_line` in bounds, symbol present). Reject/auto-retry any hallucinated reference.

**Verification:**
- Generate `course_plan.json` for the test repo and run `validator.py` — 100% of cited file paths and line ranges must pass verification.

---

### Phase 4 — Free TTS Narration & Duration Sync (`src/audio/`)
**Tasks:**
1. Salvage the `edge-tts` pipeline from `third_party/repo2video` into `src/audio/tts_engine.py`.
2. For each `SceneSpec`, synthesize `scene_<id>.mp3` + word/subtitle timestamps (`.srt` / `.vtt`).
3. Measure exact audio length with `ffprobe` / `mutagen` and write `duration_sec` back into each `SceneSpec` in `course_plan.json`.

**Verification:**
- All scene `.mp3` files are generated with non-zero duration and `course_plan.json` has exact `duration_sec` values.

---

### Phase 5 — Dual Video Renderers (Manim + Remotion)
**Tasks:**
1. **Manim Engine (`src/renderers/manim_engine/`):**
   - Extract the **Planner → Coder (auto-fix) → VLM Critic** loop from `third_party/Code2Video`.
   - Wire `src/llm/client.py` into it (replacing hardcoded OpenAI calls).
   - Pass `SceneSpec.duration_sec` as a target duration constraint so Manim `self.wait(...)` and `run_time` match the voiceover.
   - Make the VLM Critic gracefully fall back to deterministic Manim bounding-box overlap checks if no VLM API key is configured.
2. **Remotion Code-Editor Renderer (`remotion/` + `src/renderers/remotion_bridge.py`):**
   - Extract the Remotion + Shiki composition templates (code editor with line highlighting, folder-tree view, chapter title cards) from `third_party/repo2video`.
   - Build `remotion_bridge.py` to write `props.json` (actual source code sliced from the pinned commit + highlighted line ranges + `duration_sec`) and run `npx remotion render` to produce `scene_<id>.mp4`.

**Verification:**
- Render 1 Manim scene (architecture/concept) and 1 Remotion scene (real code walkthrough) for the test repo and verify both `.mp4` files play cleanly and match their audio durations.

---

### Phase 6 — FFmpeg Course Composer, Companion HTML & CLI (`src/composer/`, `src/cli.py`)
**Tasks:**
1. **Video Composer (`src/composer/video_composer.py`):** Salvage FFmpeg scripts from `repo2video` to mux each scene's video + `.mp3` + burned/soft subtitles, concatenate per-chapter MP4s, and stitch the final `course.mp4` with FFmpeg chapter metadata.
2. **Companion HTML (`src/composer/html_companion.py`):** Salvage `repo-tutor`'s multipage offline HTML guide template, linking each chapter to its transcript, verified code snippets, and Mermaid architecture diagram.
3. **CLI (`src/cli.py`):** Wire `repotutor generate <github_url> [--max-chapters N] [--skip-vlm]` end-to-end.

**Verification:**
- Run `repotutor generate https://github.com/The-Pocket/PocketFlow --max-chapters 2` end-to-end and inspect `output/PocketFlow/course.mp4`, `output/PocketFlow/chapters/`, and `output/PocketFlow/companion_site/index.html`.

---

## 5. How to Hand This to Claude Code

Paste this prompt into Claude Code inside `/home/adityapatra/Documents/GitHub/Repo-Tutor`:

> Read `repotutor_idea.md` and `IMPLEMENTATION_PLAN.md`. We are building RepoTutor by salvaging and connecting existing open-source repos rather than rewriting from scratch. Execute **Phase 1** first: set up the project skeleton, `pyproject.toml`, `.env.example` (supporting free OpenAI-compatible/Gemini/Groq/Ollama endpoints via `litellm`), `src/llm/client.py`, and shallow-clone the 5 upstream repos into `third_party/`. Stop after Phase 1 verification passes and report what you set up before moving to Phase 2.
