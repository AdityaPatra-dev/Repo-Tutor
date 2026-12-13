# RepoTutor — Animation & Video Generation Audit

> **Summary:** Your observation is 100% accurate in the codebase. RepoTutor's default V2 pipeline produces clean, synced videos, but **only generates one overall architecture flow diagram** and relies on **simple line-highlighting code cards** for individual files—leaving half of its built-in Remotion animation primitives, all 8 Remocn motion presets, the Manim engine, and the Python runtime tracer completely unused.

---

## 1. How Video Generation Currently Works (End-to-End Pipeline)

By default (`v2=True`, `max_chapters=4`, `full_course=False` in [src/cli.py](src/cli.py#L32-L43) and [src/gui.py](src/gui.py#L70-L74)), running RepoTutor executes 6 phases:

| Phase | Module | What It Actually Does |
| :--- | :--- | :--- |
| **Phase 2: Ingestion** | [src/ingest/pipeline.py](src/ingest/pipeline.py), [code_graph.py](src/ingest/code_graph.py) | Clones/reads the repo, builds a Tree-sitter + NetworkX `MultiDiGraph`, and ranks symbols with PageRank. |
| **Phase 3: Curriculum** | [src/curriculum/planner.py](src/curriculum/planner.py) | Plans chapters: 1 repo overview + 1 overall architecture scene + `max_chapters - 2` code chapters (only ~2 files by default) + 1 contribute finale. |
| **Phase 3B: Co-Design** | [src/curriculum/v2_storyboarder.py](src/curriculum/v2_storyboarder.py#L777-L934) (`codesign_scene_async`) | Calls the LLM per scene to split narration into segments and pick visual targets (`repo_intro`, `arch_flow`, or `execution_trace`). |
| **Phase 4 / 4B: Audio** | [src/audio/tts_engine.py](src/audio/tts_engine.py), [word_sync.py](src/audio/word_sync.py) | Generates Edge TTS `.mp3`/`.wav` per segment (`synthesize_segmented_audio`) and captures exact `[startFrame, endFrame]` windows + `WordTiming` at 30fps. |
| **Phase 5: Rendering** | [src/curriculum/v2_storyboarder.py](src/curriculum/v2_storyboarder.py#L159-L745) (`build_deterministic_direction`), [src/renderers/remotion_bridge.py](src/renderers/remotion_bridge.py) | Converts each scene into an `AnimationDirectionV2` JSON payload and renders it via `npx remotion render` (`RepoTutorV2Scene` in [remotion/src/components/V2SceneRouter.tsx](remotion/src/components/V2SceneRouter.tsx)). |
| **Phase 6: Composition** | [src/composer/video_composer.py](src/composer/video_composer.py), [html_companion.py](src/composer/html_companion.py) | Concatenates scene MP4s with `ffmpeg` (`xfade` + chapter metadata) into `course.mp4` and builds `companion_site/index.html`. |

---

## 2. Why It Only Shows an Overall Flow Diagram & Has Limited Animation

### 2.1 Only 4 of 8 Remotion V2 Primitives Are Actually Emitted
[remotion/src/components/V2SceneRouter.tsx](remotion/src/components/V2SceneRouter.tsx#L22-L131) supports **8** distinct animation primitives, but [src/curriculum/v2_storyboarder.py](src/curriculum/v2_storyboarder.py) **only ever emits 4 of them**:

| Primitive | Remotion Component | Emitted by `v2_storyboarder.py`? | What It Does |
| :--- | :--- | :---: | :--- |
| `repo_intro` | [RepoIntroScene.tsx](remotion/src/primitives/RepoIntroScene.tsx) | **Yes** | GitHub card, animated tech-stack icons, language % bar, folder tree accordion |
| `arch_flow` | [ArchFlowScene.tsx](remotion/src/primitives/ArchFlowScene.tsx) | **Yes** | ELK.js node-edge diagram, animated packet dots along edges, node highlights, gentle camera focus |
| `execution_trace` | [ExecutionTraceScene.tsx](remotion/src/primitives/ExecutionTraceScene.tsx) | **Yes** | 2-column Shiki code view + Input/Output state cards, line highlights, vertical scroll |
| `terminal_demo` | [TerminalDemoScene.tsx](remotion/src/primitives/TerminalDemoScene.tsx) | **Yes** | Simulated terminal commands & stdout for the `contribute` finale |
| `magic_code` | [MagicCodeScene.tsx](remotion/src/primitives/MagicCodeScene.tsx) | **NO (Unused)** | `shiki-magic-move` smooth code morphing, token transitions, margin callouts |
| `sequence_flow` | [SequenceFlowScene.tsx](remotion/src/primitives/SequenceFlowScene.tsx) | **NO (Unused)** | Time-ordered actor lifelines for async calls, APIs, queues, and cross-file interactions |
| `memory_state` | [MemoryStateScene.tsx](remotion/src/primitives/MemoryStateScene.tsx) | **NO (Unused)** | Animated variables, object references, stacks/queues, and data-structure mutations |
| `diff_evolution` | [DiffEvolutionScene.tsx](remotion/src/primitives/DiffEvolutionScene.tsx) | **NO (Unused)** | Animated before/after code evolution |

Because `magic_code`, `sequence_flow`, `memory_state`, and `diff_evolution` are never selected by `codesign_scene_async` or `build_deterministic_direction`, **every non-overview, non-contribute scene falls back to `execution_trace`**.

### 2.2 Per-File Scenes Have No Flow Diagrams—Only Code + Static State Cards
- In [src/curriculum/planner.py](src/curriculum/planner.py#L373-L401), **only Chapter 1** (`ch01_s01_overview`) creates an `architecture` scene (`arch_flow`) representing the whole repository's top-level modules/entry points.
- Every subsequent file chapter—both in default mode ([planner.py#L414-L447](src/curriculum/planner.py#L414-L447)) and in `--full-course` mode ([planner.py#L748-L810](src/curriculum/planner.py#L748-L810), which splits up to 40 files into 75-line chunks)—creates `scene_kind="code_walkthrough"` scenes.
- In `v2_storyboarder.py`, all `code_walkthrough` scenes map exclusively to `execution_trace`. There is **no per-file control-flow graph, per-file function call diagram, or per-file sequence diagram**.

### 2.3 Inside `ExecutionTraceScene`, Motion Is Subtle by Design
Looking at [remotion/src/primitives/ExecutionTraceScene.tsx](remotion/src/primitives/ExecutionTraceScene.tsx#L105-L120):
- Camera movement is intentionally restrained (`targetScale = step.focusTarget === "overview" ? 1.0 : 1.035` — a 3.5% zoom).
- Per-step animation consists of highlighting `highlightLines` (or `subEvents` stepping through lines every ~1.5s), scrolling the code pane if >18 lines, and updating static key/value cards on the right.
- There are no animated data packets flowing between functions, no live AST/call-stack expansion, and no animated data-structure mutations.

### 2.4 Manim & Remocn Engines Are Bypassed in Default V2 Mode
The repository actually contains two other animation systems that are **skipped** when `v2=True` (the default in [src/cli.py#L121-L178](src/cli.py#L121-L178)):
1. **Manim Engine** ([src/renderers/manim_engine/engine.py](src/renderers/manim_engine/engine.py)): LLM-generated Manim CE scenes with `TeachingScene`, SVG icons, `MoveAlongPath` glowing data packets, `LaggedStart`, `Transform`, and VLM layout checks. Only runs when `--v1` is passed (`v2=False`), and even then only for `renderer == "manim"` scenes.
2. **Remocn Presets** (`remotion/src/remocn/`): 8 dedicated motion templates (`neural-pulse`, `deploy-pipeline`, `flow-builder`, `sankey-flow`, `branch-tree`, `graph-relayout`, `agent-run`, `code-morph`) routed by [RemocnSceneRouter.tsx](remotion/src/components/RemocnSceneRouter.tsx). Only used in V1 `RepoTutorScene` when `remocnPreset` is set.

### 2.5 Runtime Tracer Is Disconnected (`static_inference` Only)
[src/trace/python_tracer.py](src/trace/python_tracer.py) exists to capture real `sys.settrace` execution data (function calls, variable snapshots, state diffs, return values), but it is **never imported or called** in [src/cli.py](src/cli.py) or [src/curriculum/v2_storyboarder.py](src/curriculum/v2_storyboarder.py). Every `AnimationDirectionV2` is tagged `provenance="static_inference"`, meaning `inputEntries` and `outputEntries` are static regex extractions (`_extract_code_facts`) or LLM-guessed labels rather than live animated execution traces.

### 2.6 Default Scope Only Covers ~2 Code Files
With default settings (`max_chapters=4`, `full_course=False`):
- Chapter 1 = Repo Intro + Overall Architecture Flow
- Chapters 2–3 = `budget = max(1, max_chapters - 2)` = **only 2 files**
- Chapter 4 = Contribute Terminal

Unless `--full-course` is enabled (which tours up to 40 files in 75-line chunks), most files in the repository are not covered at all.

---

## 3. Summary of Gaps vs. "Top-Tier Complex Animation"

| Dimension | Current Behavior | Why It Feels Limited |
| :--- | :--- | :--- |
| **Scene Variety** | 4 primitives (`repo_intro`, `arch_flow`, `execution_trace`, `terminal_demo`) | 4 richer primitives (`magic_code`, `sequence_flow`, `memory_state`, `diff_evolution`) are built in Remotion but never emitted. |
| **Per-File Visuals** | Code editor + static key/value cards (`execution_trace`) | No per-file call graph, control-flow diagram, or sequence flow; only 1 overall `arch_flow` for the whole repo. |
| **Motion Complexity** | Line highlights, 1.035x zoom, edge packet dots in Ch 1 | No code morphing (`shiki-magic-move`), no animated memory/stack/queue mutations, no Manim mathematical/conceptual animations in V2. |
| **Data Grounding** | Static AST/regex + LLM text | `src/trace/python_tracer.py` is not wired in, so no real runtime state transitions are animated. |
| **File Coverage** | 2 files by default (`max_chapters=4`) | Requires `--full-course` to cover up to 40 files, and even then all 40 files use the same `execution_trace` layout. |

---

## 4. What Would Upgrade This to Top-Tier Complex Animations

1. **Wire the 4 Unused V2 Primitives into `v2_storyboarder.py`:**
   - Emit `sequence_flow` for multi-function / API / async call chains (using `CodeGraph` call paths).
   - Emit `memory_state` for algorithms, state machines, queues, caches, and data transformations.
   - Emit `magic_code` (`shiki-magic-move`) when explaining how a function transforms or refactors step-by-step.
   - Emit `diff_evolution` when contrasting input/output or before/after patterns.
2. **Generate Per-File Flow & Sequence Scenes (Not Just Overall):**
   - For each core file in `planner.py`, generate a **2-part visual**: (a) a per-file `arch_flow` or `sequence_flow` showing how functions/classes inside that file call each other and external modules, followed by (b) `execution_trace` / `memory_state` / `magic_code` for the key functions.
3. **Connect `src/trace/python_tracer.py` to `v2_storyboarder.py`:**
   - Run sandboxed traces on entry points or tests to populate `observed` `MemoryStateScene` and `ExecutionTraceScene` payloads with real runtime values.
4. **Hybrid V2 + Manim / Remocn Mode:**
   - Allow `v2_storyboarder.py` / `cli.py` to route conceptual, math, or complex multi-stage data-flow scenes to `manim_engine` or `remocn` presets instead of disabling them completely whenever `v2=True`.

---

## 5. Pros & Cons of Each Proposed Upgrade

### 5.1 Wiring the 4 Unused Primitives + Deterministic Scene Router
- **Pros:**
  - **Immediate visual variety:** Courses stop looking like the same 2-column code card repeated across every chapter.
  - **Zero new frontend work:** All 4 Remotion components (`MagicCodeScene`, `SequenceFlowScene`, `MemoryStateScene`, `DiffEvolutionScene`) already exist in `remotion/src/primitives/`.
  - **Higher reliability:** Deterministic rules (AST/graph signals) avoid LLM hallucinations of unsupported scene types.
- **Cons:**
  - **Storyboarder complexity:** `v2_storyboarder.py` (already 934 lines) will grow unwieldy unless split into per-primitive builders.
  - **New layout edge cases:** The 4 unused primitives are less battle-tested across arbitrary repos and may expose text clipping or label overlaps until visual QA catches them.

### 5.2 Per-File Diagrams + Enabling Feature Journeys in Default Mode
- **Pros:**
  - **Directly solves the "overall-only diagram" limitation:** Viewers see how functions inside a file call each other and how requests flow across files (`_build_feature_journey_chapter` in [planner.py](src/curriculum/planner.py#L708-L745) already exists, but is currently gated behind `full_course=True`).
  - **Better comprehension:** Understanding a file's internal structure before reading its lines makes complex modules much easier to follow.
- **Cons:**
  - **Longer videos & higher render cost:** Adding a flow/sequence scene per core file roughly doubles scene count, Remotion renders, and TTS calls.
  - **Noise on trivial files:** Small utility/config files shouldn't get flow diagrams—must filter by PageRank/complexity.
  - **Static call-graph blind spots:** Tree-sitter misses dynamic dispatch, callbacks, decorators, and dependency injection, so diagrams must stay tagged `static_inference`.

### 5.3 Sandboxed Runtime Tracing (`sys.monitoring` / `python_tracer.py`)
- **Pros:**
  - **True execution accuracy:** Shows *real* variable values, state mutations, and return objects instead of LLM-guessed `inputEntries` / `outputEntries`.
  - **Higher trust:** Eliminates hallucinated runtime behavior.
- **Cons:**
  - **Hardest to make reliable:** Many repos fail to run out of the box (missing `.env`, DBs, API keys, OS dependencies, or broken tests).
  - **Security risk without real isolation:** Executing arbitrary cloned repos requires a container/VM sandbox (CPU, memory, network, and timeout limits); `sys.settrace` / `sys.monitoring` is not a security boundary.
  - **Python-only initially:** TypeScript, Go, Rust, and Java repos still fall back to static inference unless separate language tracers are added.
  - **Trace bloat:** Loops and large objects require aggressive sampling and truncation.

### 5.4 Importance-Based / Adaptive Curriculum (Replacing Fixed `max_chapters=4`)
- **Pros:**
  - **Scales naturally with repo size:** Small repos get a crisp 5–8 chapter tour; large repos focus on the 15–20 most central modules instead of truncating at 2 files or dumping 40 raw file chunks.
- **Cons:**
  - **Unpredictable render time & cost:** Users need an estimated scene count/duration preview before rendering starts.
  - **Heuristic misses:** PageRank/entry-point ranking can occasionally under-rank decoupled handlers (e.g., string-dispatched workers or plugins).

### 5.5 Hybrid Remotion + Manim (Routing Conceptual/Algorithm Scenes to Manim)
- **Pros:**
  - **Top-tier visual polish for algorithms & math:** Manim excels at smooth geometric transformations, algorithm mechanics, and custom visual metaphors.
- **Cons:**
  - **Slow & fragile pipeline:** Requires LaTeX/Cairo/Pango, LLM-generated Manim Python code frequently needs auto-fix retries, and layout overlaps often require VLM checks.
  - **Visual inconsistency:** Mixing Manim's aesthetic with Remotion's dark GitHub-style UI can feel jarring unless styling and transitions are tightly matched.

### 5.6 Automated Visual QA (DOM Bounding-Box + Keyframe Checks)
- **Pros:**
  - **Catches visual regressions before export:** Detects clipped code, overlapping diagram nodes, blank frames, and out-of-sync captions automatically.
- **Cons:**
  - **Extra compute overhead:** Headless DOM checks or keyframe inspections add time to every run, and false positives can trigger unnecessary re-renders.

---

## 6. Recommended Pragmatic Order of Operations

1. **Highest ROI first (Low risk, immediate visual jump):**
   - Wire the **4 unused V2 primitives** + deterministic scene router in `v2_storyboarder.py`.
   - Enable `_build_feature_journey_chapter()` in default mode and add **selective per-file `arch_flow` / `sequence_flow` scenes** for high-PageRank files only.
   - Anchor `subEvents` to `WordTiming` timestamps to eliminate 8–12s static holds.
2. **Second (Quality & scaling):**
   - Add **importance-based curriculum sizing** (with a duration/cost preview) and **DOM bounding-box / keyframe QA** in `v2_qa.py`.
3. **Last / Optional (High complexity):**
   - Add **opt-in sandboxed runtime tracing** (`sys.monitoring` on Python 3.12+ with `sys.settrace` fallback) for repos with runnable tests/examples.
   - Add **selective Manim routing** only for conceptual/algorithmic/math-heavy scenes.

---

## 7. Pre-Render Cost & Duration Preview (After Phase 3)

Before running Edge TTS (Phase 4) and Remotion rendering (Phase 5), `course_plan.json` already defines the full scene list. Printing a quick preview lets the user confirm or adjust `--quality` / chapter scope before committing:
- **AI / LLM Cost:** `planner.py` uses ~2 planning/enrichment calls, and `codesign_scene_async` makes **1 LLM call per scene** (skipping `contribute`). Local/free endpoints cost \$0; paid APIs scale linearly with scene count.
- **Compute / Render Time Cost:** The main bottleneck on CPU is `npx remotion render` (headless Chromium + PNG capture). Showing estimated total chapters, scenes, video duration, LLM calls, and estimated render time prevents surprise multi-hour runs.

---

## 8. Long-Form Kaggle Rendering Architecture (1080p, Parallel CPU + T4 GPU)

For long-form courses (e.g., **2.5 hours / 270,000 frames @ 30fps** at `balanced` 1080p), a single Kaggle session risks hitting the **12-hour session limit** and **~20 GB `/kaggle/working` disk cap**.

### 8.1 Recommended 1-Account, 3-Notebook Pipeline
Using **one Kaggle account** (compliant with Kaggle Terms of Use) with **Notebook Output Chaining**:
1. **Local PC (Prep):** Run ingestion, LLM co-design, Edge TTS, and `export_render_package()` (~10–25 min for 2.5 hrs). Upload `render_package/` (~50–200 MB) as a Kaggle Dataset.
2. **Notebook 1 — CPU Batch A (`Save & Run All`, 0 GPU quota):**
   - 4 CPU cores, ~29–30 GB RAM, 12-hr limit.
   - Renders Chapters `1..N/2` into `/kaggle/working/video/` (`skip_compose=True`).
3. **Notebook 2 — CPU Batch B (`Save & Run All` in parallel, 0 GPU quota):**
   - 4 CPU cores, ~29–30 GB RAM, 12-hr limit.
   - Renders Chapters `N/2+1..N` into `/kaggle/working/video/` (`skip_compose=True`).
   - *Tip:* Balance batches by estimated scene duration/complexity rather than raw chapter count, and benchmark 2–3 representative chapters first.
4. **Notebook 3 — T4 GPU Final Composition (~25–50 min GPU quota):**
   - Attaches **Notebook 1 output + Notebook 2 output + `render_package` dataset** as inputs.
   - Combines all scene MP4s and runs `compose_course_video()` using `h264_nvenc` on the T4 GPU.
   - *Note:* `h264_nvenc` accelerates H.264 encoding, while `xfade` transitions and `loudnorm` audio processing still run on CPU.
   - *Disk tip:* Use `--crf 18` (instead of `14`) on 2.5-hr 1080p courses to keep intermediate + final MP4s comfortably under Kaggle's 20 GB limit.

### 8.2 Realistic End-to-End Wall-Clock Time (1 Repo)
| Course Size | Local Prep + Upload | Kaggle Parallel CPU Render (2 Notebooks) | Kaggle T4 GPU Composition | Total Wall-Clock |
| :--- | :---: | :---: | :---: | :---: |
| **Medium (15–30 min, 8–12 ch)** | ~3–7 min | ~15–25 min | ~5–10 min | **~25–40 min** |
| **Long-Form (2.5 hr, 30+ ch)** | ~12–28 min | ~3.5–5 hours | ~25–50 min | **~4.5–6 hours** |

*(Add ~1–3 min per scene if Manim scenes are enabled; 3 parallel CPU notebooks can cut the 2.5-hr render phase to ~2.5–3.5 hours if none queue.)*

### 8.3 Small Code Addition Needed in `render_package.py`
Currently, [src/composer/render_package.py](src/composer/render_package.py) and [notebooks/kaggle_render_worker.py](notebooks/kaggle_render_worker.py) render all scenes in `course_plan.json` in one call. To support the 3-notebook split, add:
1. `chapter_range` (or `start_chapter` / `end_chapter`) + `skip_compose=True` parameters on `render_from_package()`.
2. A `compose_from_batches()` helper (with a `manifest.json` / scene-count verification) that gathers rendered `video/*.mp4` files from multiple input directories and runs `compose_course_video()`.

---

## 9. Detailed Upgrade Blueprint for Maximum Output Quality

With rendering time solved via Kaggle batching, these upgrades target **visual richness, educational depth, and polish**:

### 9.1 Deterministic Scene-Selection Engine & All 8 Primitives (`src/curriculum/v2_storyboarder.py`)
Refactor `v2_storyboarder.py` into clean per-primitive builders and route scenes deterministically from AST / `CodeGraph` signals instead of defaulting everything to `execution_trace`:

| Code / Repo Signal | Selected Primitive | Visual Goal |
| :--- | :--- | :--- |
| Repo root & folder tour | `repo_intro` | GitHub card, animated tech icons, language % bar, folder tree |
| Module / subsystem architecture | `arch_flow` | ELK.js topology, glowing data packets, camera focus |
| Multi-file call chain, API, async/queue | `sequence_flow` | Time-ordered actor lifelines & async message arrows |
| Loops, collections, state machines, caches | `memory_state` | Live variable boxes, stack/queue/object state mutations |
| Step-by-step code construction / refactor | `magic_code` | `shiki-magic-move` smooth token morphs & margin callouts |
| Before/after bug fix or optimization | `diff_evolution` | Side-by-side / animated before→after code evolution |
| Line-by-line function walkthrough | `execution_trace` | Shiki code spotlight + live input/output state cards |
| Setup, CLI, test commands | `terminal_demo` | Animated terminal command typing & stdout |

- **Complexity threshold (no redundant scenes):** Only chain 2 complementary primitives for genuinely complex functions/handlers (e.g., auth + DB + async worker). Simple single-purpose helpers stay as one concise `execution_trace` scene.
- **Confidence-scored fallback:** Score each candidate primitive from static/graph signals (`high`: verified call path or AST-detected loop; `medium`: LLM-inferred mutation; `low`: guessed async relationship). If confidence is below threshold, fall back to `execution_trace` rather than inventing a speculative `sequence_flow` or `memory_state` diagram.

### 9.2 Per-File & Cross-File Visual Depth (`src/curriculum/planner.py` + `src/ingest/code_graph.py`)
- **Enable `_build_feature_journey_chapter()` in default mode** (currently only called when `full_course=True`) so every course shows at least one end-to-end request/data journey across files.
- **Selective per-file flow diagrams:** For high-PageRank / core files (skipping trivial configs/utils), generate a per-file `arch_flow` or `sequence_flow` showing how internal classes/functions call each other and external modules before diving into line-level walkthroughs.
- **Adaptive curriculum modes + pre-render storyboard review:** Replace the fixed `max_chapters=4` with three explicit modes—`quick` (5–8 chapters), `complete` (10–20 chapters ranked by PageRank + entry points + tests), and `deep` (full file/function deep dive). After Phase 3, emit a reviewable storyboard summary (chapters, scene primitives, narration excerpts, and estimated duration/cost from Section 7) so bad picks can be caught before rendering.
- **Smart code slicing:** Replace the hard 76-column / 75-line blind chunking in `_extract_code` with AST function/class boundaries so functions aren't cut in half mid-explanation.

### 9.3 Continuous Motion & Frame-Exact Pacing (`subEvents` + `WordTiming`)
- **Eliminate 8–12s static holds (with reading pauses):** Populate `subEvents` inside every `ArchStepV2`, `ExecutionStepV2`, `SequenceFlowPayload`, and `MemoryStatePayload` anchored to `WordTiming` millisecond boundaries every **1–2 seconds**, while allowing intentional brief holds when the viewer needs to read dense code lines.
- **Purposeful camera choreography:** Use consistent framing rules—hold still when the viewer needs to read code, zoom into active nodes/blocks during detailed explanation, pan along active edges/packets, and pull back to `overview` at transitions.

### 9.4 Grounded Runtime Execution (`src/trace/python_tracer.py`)
- **Upgrade to `sys.monitoring` (Python 3.12+)** with `sys.settrace` fallback, executed inside an **isolated sandbox/container** (CPU, memory, network, and timeout caps—never run untrusted repo code in the main RepoTutor process).
- **Feed real `observed` data into visuals:** Capture function calls, return values, exceptions, and sampled variable diffs from repo tests/examples so `MemoryStateScene` and `ExecutionTraceScene` display verified `observed` values (clearly distinguishing `observed` from `static_inference`).

### 9.5 Selective Hybrid Manim + Remotion (`src/renderers/manim_engine/engine.py`)
- Keep **Remotion V2** as the primary engine for software architecture, code, sequences, and terminals.
- Selectively route **conceptual, mathematical, or geometric algorithm scenes** to Manim, matching the Remotion dark theme (`#0d1117` background, consistent palette/fonts) so Manim and Remotion scenes cut together seamlessly.

### 9.6 4-Layer Visual, Content & Media QA (`src/qa/v2_qa.py` + `src/curriculum/validator.py`)
1. **Structural & Provenance QA:** Schema validation, verified repo file/line refs, event DAG conflict checks (existing `audit_direction`).
2. **Content Correctness QA (Extend `validator.py`):** Cross-check `MemoryState` / `ExecutionTrace` input/output values, function call relationships, and narration claims against AST facts and observed traces so animations never teach inaccurate values.
3. **Geometric / Pixel QA (New):** Headless DOM bounding-box check inside Remotion + sampled keyframe PNG checks to catch clipped text, overlapping nodes, or blank frames *before* full batch rendering.
4. **Media QA:** `ffprobe` stream, resolution (`1920x1080`), frame rate (`30fps`), audio-sync, and loudness (`-16 LUFS`) verification (`verify_rendered_mp4`).

### 9.7 Audio & Encoding Polish (`src/audio/` + `src/composer/video_composer.py`)
- **TTS Provider Abstraction:** Keep Edge TTS as default, with an optional offline local fallback (Kokoro / Piper) behind a unified `TTSEngine` interface so batch runs never stall on rate limits.
- **Clean Final Mastering:** `1080p30` (`--scale 1`, `--crf 16–18`, `yuv420p`), consistent `loudnorm=I=-16:TP=-1.5:LRA=11`, smooth `xfade` transitions, and embedded `FFMETADATA1` chapter markers.

### 9.8 3-Repo Quality Gate (Before Runtime Tracing & Manim)
Once **deterministic scene selection (9.1)**, **per-file/cross-file depth (9.2)**, and **WordTiming `subEvents` (9.3)** are wired, validate end-to-end on **3 substantially different repositories** before building heavier infrastructure:
1. A **Python backend** (API / async / database flow).
2. A **TypeScript / React application** (UI + state + module graph).
3. An **algorithm / data-structure repository** (loops, mutations, state transforms).

Verify that an unfamiliar developer can explain each repo's architecture and core execution paths after watching the generated course.
