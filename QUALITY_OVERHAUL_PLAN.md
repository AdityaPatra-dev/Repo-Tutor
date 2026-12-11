# Repo-Tutor V2 — Final Frozen Blueprint (7-Stage Roadmap)

> **Status:** Frozen for execution. No further architecture rewrites until the **First Quality Milestone** (one studio-grade 15-second real-function clip) is rendered and visually verified.

---

## 1. Core Architectural Decisions

1. **Single Primary Renderer (Remotion):**
   - React + SVG + CSS Flexbox (internal card layout) + **ELK.js** (graph topology & edge routing) + **Shiki / `shiki-magic-move`** (syntax highlighting & code morphs).
   - **Explicitly postponed / removed from default path:** Manim, Blender, 1440p/4K, elaborate SFX libraries, and automated VLM self-repair loops.
2. **Design System & Restraint Before Effects:**
   - Consistent typography (**18–24px** readable code at 1080p30), spacing grid, semantic colors, and clean depth. No gratuitous neon glow or floating particles.
3. **Purposeful Camera Rules:**
   - **Zoom in** to inspect detail, **pan** to follow data flow, **pull back** for system overview, **hold still** when the viewer needs to read code.
4. **Frame-Based, Multi-Layer Animation Timeline (Shared Schema):**
   - One shared JSON Schema contract drives both Pydantic validation and TypeScript props.
   - Events use `start_frame`, `duration_frames`, `layer`, `target`, and `depends_on` — allowing simultaneous non-conflicting animations (e.g., node reveal + packet move + code highlight) while rejecting same-property conflicts.
5. **Trace Provenance & Evidence Integrity:**
   - Every state transition carries a provenance tag: `observed` | `test_derived` | `static_inference` | `illustrative`.
   - Every file path, symbol, and line range is verified against the repository on disk before rendering.

---

## 2. First Quality Milestone (Gate Before Full Automation)

Build **one 15-second 1080p30 animation** explaining a real function from `pocketflow-tutorial` (e.g., `FetchRepo`) containing:
- [ ] Crisp, readable 18–24px Shiki source code.
- [ ] Cohesive visual layout with zero clipping, broken arrows, or overlapping elements.
- [ ] Line/token highlighting synchronized to narration.
- [ ] A real input-to-output state transformation.
- [ ] At least one purposeful camera movement and one smooth state transition.
- [ ] Correct technical explanation understandable without reading the raw source file.

---

## 3. The 7-Stage Implementation Roadmap

### Stage 0 — Rendering Foundation
- Verify & upgrade `ffmpeg` encoding (`libx264 -crf 16 -profile:v high -pix_fmt yuv420p` via RPM Fusion `ffmpeg`, or `libsvtav1 -crf 20` fallback).
- Render Remotion with lossless PNG intermediate frames (`--image-format=png`) at `1920x1080 @ 30fps`.
- Install `elkjs`, `shiki`, `shiki-magic-move`, `lucide-react` inside `remotion/`.
- **Exit Condition:** Typography & motion test clip renders cleanly at 1080p30 with verified `ffprobe` metrics and zero text smearing.

### Stage 1 — Visual Design System & Asset Library
- Define `remotion/src/design/tokens.ts` (typography scale with 18–24px code, 8px spacing grid, semantic execution colors, surface hierarchy, camera & easing rules).
- Establish a consistent SVG asset system (`lucide-react` for UI/generic icons + curated SVGs for servers, databases, queues, files, terminals).
- **Exit Condition:** Design system reference sheet renders cleanly with zero visual clutter.

### Stage 2 — Six Standalone Motion Primitives + Golden-Scene Suite
Manually build and polish 10–15s standalone clips (no AI generation yet):
1. `RepoIntroScene` — hook, kinetic title, folder/entry-point reveal, CLI run.
2. `ArchFlowScene` — `elkjs` topology (content-measured nodes, port/spacing rules) + SVG edges + data packets + purposeful camera.
3. `MagicCodeScene` — `shiki-magic-move` smooth morphs, line spotlighting, margin callouts.
4. `ExecutionTraceScene` — code step-through paired with live input → state → output diffs.
5. `SequenceFlowScene` — time-ordered lifelines for async calls, APIs, queues, and events.
6. `MemoryStateScene` — variables, object references, stacks/queues, and data-structure mutations.
- **Golden-Scene Test Suite:** Fixed regression clips (simple Python function, nested function, large graph, circular deps, async flow, long lines, large JSON, deep directory tree) re-rendered on renderer changes.
- **Exit Condition:** **First Quality Milestone** passes manual human review; all 6 primitives & golden scenes render cleanly.

### Stage 3 — Execution & Evidence Engine (`src/trace/`)
- Sandboxed Python trace adapter (`sys.settrace` / controlled test fixtures) capturing function calls, selected variable snapshots, state diffs, return values, and secret redaction.
- Static inference fallback (Tree-sitter + NetworkX) explicitly tagged `static_inference`.
- **Exit Condition:** Trace JSON accurately captures real runtime state diffs with provenance tags.

### Stage 4 — Teaching Planner & Visual Director (`src/curriculum/`)
- Two-stage planning:
  1. **Pedagogical Planner:** Identifies core takeaway, prerequisites, simplest example, common misconception, and supporting repo evidence.
  2. **Visual Director:** Emits validated `AnimationDirection` JSON against the shared Pydantic/TypeScript contract.
- **Exit Condition:** 100% schema & evidence validation pass rate on a 2-chapter repo plan.

### Stage 5 — Frame-Based Audio Synchronization (`src/audio/`)
- Capture Edge TTS `WordBoundary` millisecond timestamps into `timings.json`, convert to exact frame numbers at 30fps (`Math.round((ms / 1000) * 30)`), and drive visual events from the unified frame timeline.
- **Exit Condition:** Measured audio/visual alignment verified on rendered output.

### Stage 6 — Four-Layer QA & Studio Video Composer (`src/qa/`, `src/composer/`)
- **4 QA Layers:**
  1. *Structural:* valid schema, repo source refs, event dependency DAG.
  2. *Geometric:* bounds/clipping, collisions, safe margins.
  3. *Temporal:* abrupt jumps, flicker, inconsistent durations.
  4. *Educational:* human review confirming the visual explains the narration.
- Final `ffmpeg` muxing with High-profile H.264 (`CRF 16`), loudness normalization (`loudnorm=-16:TP=-1.5:LRA=11`), and chapter metadata.
- **Exit Condition:** End-to-end run on an unfamiliar supported repo produces a sharp, accurate, well-paced `course.mp4`.
