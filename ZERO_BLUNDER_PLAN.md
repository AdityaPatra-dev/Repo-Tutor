# Zero-Blunder & Co-Designed Storyboard Plan

> **Goal:** Eliminate every hardcoded PocketFlow-specific label, dummy/placeholder state card, and narration-to-visual mismatch so *any* repository produces a deeply explained, accurate, and dynamically synchronized video.

---

## 1. Exact Audit of Remaining Blunders & Placeholders

| Location | What Is Wrong Right Now | Why It's a Blunder |
| :--- | :--- | :--- |
| `remotion/src/primitives/ExecutionTraceScene.tsx` | Card headers are hardcoded as `"INPUT · shared"` and `"OUTPUT · prep_res"`. | On `main.py`, `flow.py`, or any non-PocketFlow repo (FastAPI, React, Go, etc.), the video falsely labels inputs/outputs as `shared` and `prep_res`. |
| `src/curriculum/v2_storyboarder.py` | `ExecutionTracePayload` puts `symbol: nodes.py` in `inputEntries` and regex-matched assignment lines or `focus: file:line` in `outputEntries`. | Looks like a generic placeholder instead of explaining the actual function parameters, inputs, and return values. |
| `src/curriculum/v2_storyboarder.py` | `ArchFlowPayload` uses generic `"Pipeline stage"` subtitles and `"next"` edge labels when extracting CamelCase symbols from narration. | Loses the real module file paths and real data-flow labels from `CodeGraph`. |
| `src/curriculum/planner.py` ↔ `v2_storyboarder.py` | Narration is written *before* visuals exist; `v2_storyboarder.py` tries to guess visuals afterward. | Causes narration and screen content to drift apart (e.g., speaking about concepts not shown on screen). |
| `src/trace/` (Stage 3) | Built and unit-tested, but not connected to `v2_storyboarder.py` / `cli.py`. | Runtime state cards can't show real `test_derived` snapshots yet. |

---

## 2. How We Will Handle Everything (4-Step Fix)

### Step 1 — Remove All Hardcoded `shared` / `prep_res` Labels
- Add `inputLabel?: string` and `outputLabel?: string` to `ExecutionStep` (`ExecutionTraceScene.tsx`, `v2_schema.py`, `animationDirection.ts`).
- Neutral defaults: `"INPUT"` and `"RETURN / EFFECT"` (never `"shared"` or `"prep_res"` unless the actual function uses those names).

### Step 2 — Per-Scene Co-Designed Storyboarder (Narration + Visuals Together)
Replace the disconnected "write narration blind → guess visuals" flow with **one focused LLM call per scene** backed by a **Global Repo Registry** (`CodeGraph` symbols, file paths, edges):
1. **Input to LLM:** Full function/module source (plus callers/callees from `CodeGraph`) + canonical entity IDs + allowed primitives (`arch_flow`, `execution_trace`, `magic_code`, `sequence_flow`, `memory_state`, `repo_intro`).
2. **Co-Designed Output:** Ordered `segments[]`, each containing:
   - `spoken_text`: 1–2 crisp sentences explaining that step in depth (inputs → logic → edge cases → output).
   - `visual`: exact `highlightLines`, `focusTarget`, `inputLabel`/`outputLabel`, `inputEntries`/`outputEntries` (or `activeNodes`/`activeEdges` + real `edgeLabel`), and `lifecycle` (`persistent` vs `temporary`).
3. **Strict Validation Gate:** `parse_and_validate_direction()` + `audit_direction()` verify every `file_path`, `line_range`, and `symbol` against disk before rendering (with clean deterministic fallback if validation fails).
4. **WordBoundary Timing:** Edge TTS synthesizes the combined `spoken_text` with `boundary="WordBoundary"`, and `resolve_cues_to_events()` maps each segment's `spoken_text` to exact `30fps` frames.

### Step 3 — Wire `src/trace/` With Honest Provenance
- When a supported Python repo has safe callable/test fixtures, capture `test_derived` state diffs via `src/trace/python_tracer.py`.
- Otherwise, tag co-designed teaching examples honestly as `static_inference` or `illustrative` in the header badge—never misrepresenting inferred examples as live execution.

### Step 4 — Verification Criteria (Zero-Blunder Checklist)
- [ ] Zero occurrences of hardcoded `"shared"` or `"prep_res"` in `ExecutionTraceScene.tsx` or `v2_storyboarder.py`.
- [ ] Every scene's `inputLabel` / `outputLabel` / `inputEntries` / `outputEntries` / `ArchFlow` subtitles reflect **that specific file/function** (verified on `main.py`, `flow.py`, and `FetchRepo`).
- [ ] `pytest` passes all unit tests (`v2_schema`, `v2_qa`, `word_sync`, `trace_engine`) + `npx tsc --noEmit` passes.
- [ ] Fresh `course.mp4` build passes 4-layer QA (`0` errors) and frame inspection across all chapters.
