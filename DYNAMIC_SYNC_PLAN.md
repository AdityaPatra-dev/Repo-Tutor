# Dynamic Narration-Synced Visuals Plan (Lifecycle & One-Scene-First)

> **Core Principle:** *"When the narrator introduces an idea, present the visual evidence for that idea, animate the relevant relationship, and preserve the context until the viewer no longer needs it."*

---

## 1. Architecture: Narration → Semantic Cues → Timed Events → Remotion

Instead of keyword-matching words or destroying objects after every phrase:
1. **Semantic Planning (LLM / Storyboarder):** Decides *what* visual entity represents each spoken idea, with an explicit **evidence ref** and **lifecycle policy**:
   - `persistent` (`enter` → `highlight` → `return_to_normal`): Architecture nodes, code context, CLI commands.
   - `temporary` (`enter` → `animate` → `exit`): Data packets traveling between nodes, brief callout annotations.
2. **Timing Resolver (`src/audio/word_sync.py`):** Resolves each cue's `spoken_text` against Edge TTS `WordBoundary` timestamps (`ms` → `30fps` frames) and generates a **Timeline Report** (`spoken_text -> start_ms/end_ms -> target -> action -> lifecycle`).
3. **Concurrent, Stable-ID Rendering (Remotion):** Objects keep stable IDs across steps; non-conflicting events (e.g., node highlight + data packet + callout) run concurrently.

---

## 2. Incremental Implementation Order

1. **Step 1 — Fix Grounding & Scene Selection (`planner.py`, `v2_storyboarder.py`):**
   - Only inject `prerequisite_primer` for tech evidenced in `kb.files` (never inject Docker without a Dockerfile/compose file).
   - Validate narration for refusal strings / missing content and fall back to a grounded summary.
   - Route `contribute` scenes to `RepoIntroScene` with real `kb.setup_commands` / `kb.test_commands` (not `.py` code), and replace generic `lines: 27-30` placeholders.
2. **Step 2 — Semantic `VisualCue` Schema & `word_sync.py` Timeline Resolver:**
   - Add `VisualCue` + `TimedVisualEvent` + `resolve_cues_to_events()` + **Timeline Report** printer.
3. **Step 3 — Prove on ONE 50s Overview Scene (`ch01_s01_overview`):**
   - Render `ch01_s01_overview` with real TTS audio, `WordBoundary` timings, persistent architecture nodes, timed node highlights, and animated data packets.
   - Inspect timeline report + rendered frames + muxed MP4 before scaling to the remaining primitives.
