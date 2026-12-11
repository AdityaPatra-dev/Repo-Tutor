# Repo-First, Dynamic Course Architecture Plan

> **Goal:** Given *any* GitHub repository URL or local path, generate a course that thinks strictly about **that** repository—following a natural, non-static learning flow from the whole repo down to individual files, with zero hardcoded tech primers or static freezes.

---

## 1. What Went Wrong Right Now (Observed in `course.mp4`)

1. **Wrong Opening (`Quick Primer: Docker` at `t=10s`):**
   - `_inject_prerequisites()` in `src/curriculum/planner.py` saw `Dockerfile` in `kb.files` and injected a generic Docker primer as Scene 1—even though `pocketflow-tutorial` is a Python CLI/workflow repo and the user hadn't even seen the repo yet.
2. **Missing Whole-Repo Context (No GitHub Link, Image, or Full Tree):**
   - The course never showed the repository's GitHub URL, repo preview/header (`owner/repo`), or an overview of the repository file tree (*which file is where and what each file does*).
3. **Architecture Map Mismatch (`ch01_s01_overview` at `1:02`):**
   - The narrator explained the **6 pipeline nodes** (`FetchRepo`, `IdentifyAbstractions`, `AnalyzeRelationships`, `OrderChapters`, `WriteChapters`, `CombineTutorial`), while `visual_brief["nodes"]` only contained 5 raw filenames (`main.py`, `flow.py`, `utils/*`).
   - Because none of the 6 spoken node names existed in `nodes`, `resolve_cues_to_events()` couldn't match them—so none of the 6 nodes popped up!
4. **Code Scenes Still Static (4 Coarse Beats):**
   - `timing_track` (`WordBoundary`) was only wired into `ArchFlowPayload`, **not** `ExecutionTracePayload`. Code walkthroughs still held one static highlight for 10–13 seconds at a time.

---

## 2. How We Will Handle It (Template Structure, Repo-Specific Content)

**Rule:** Never hardcode *what* to say about a repo. Only standardize the **teaching sequence** (the skeleton) and fill 100% of its content from the target repository's `RepoKnowledgeBase`, `README.md`, `CodeGraph`, and `WordBoundary` timings.

### Standard 5-Stage Course Skeleton (Works for Any Repo)

1. **Stage 1 — Whole Repo & GitHub Identity (`RepoOverviewScene`):**
   - Displays the actual repo URL (`kb.repo_url`), `owner/repo` badge, GitHub OpenGraph preview image (`https://opengraph.githubassets.com/1/<owner>/<repo>` when a GitHub URL is given, with graceful fallback card for local folders), tech stack pills (`kb.tech_stack`), and a crisp 2-sentence purpose summary from `README.md`.
2. **Stage 2 — Full Repository Tree & "What Is What" (`RepoTreeScene`):**
   - Displays the repository's real directory/file structure (`kb.files` grouped cleanly at top level + key subfolders).
   - Walks through each major file/folder **one by one in sync with `WordBoundary` timings**, highlighting it and popping in its role badge (e.g., `main.py → CLI entry`, `flow.py → pipeline wiring`, `nodes.py → stage implementations`, `utils/ → LLM & crawl helpers`, `docs/ → generated examples`).
3. **Stage 3 — System Map / How Components Connect (`ArchFlowScene`):**
   - Ensures the diagram nodes **match the actual concepts/symbols named in the narration** (extracting narrated symbol/node names or `kb.top_symbols` instead of falling back to mismatched raw filenames).
   - Every named node lights up and sends/receives a data packet at the exact `WordBoundary` frame when spoken—no 18-second static holds.
4. **Stage 4 — Open Files One-by-One in Execution Order (`ExecutionTraceScene` / `MagicCodeScene`):**
   - Opens files in true dependency/execution order (`entry_points` → `flow` → core `nodes` → `utils`).
   - Wires `timing_track` (`WordBoundary`) into `ExecutionTracePayload` so every clause (~2.5–4s) advances the highlighted lines, shifts camera focus purposefully (`overview` ↔ `code` ↔ `state`), and updates extracted symbol/variable cards.
5. **Stage 5 — Run, Test & Contribute (`RepoIntroScene`):**
   - Shows the repo's actual `kb.setup_commands`, `kb.test_commands`, and best starter file.

---

## 3. Concrete Implementation Steps

1. **Remove `_inject_prerequisites()` Docker-first injection** in `src/curriculum/planner.py` and replace it with **Scene 1: Whole Repo Overview** + **Scene 2: Repo Tree ("What Is What")** grounded strictly in `kb.repo_url`, `README.md`, and `kb.files`.
2. **Add `RepoOverviewScene` & `RepoTreeScene` (or upgrade `RepoIntroScene`)** in `remotion/` supporting GitHub OpenGraph image + animated tree walk synchronized to `WordBoundary` cues.
3. **Fix `ArchFlowPayload` node matching & `ExecutionTracePayload` `WordBoundary` sync** in `src/curriculum/v2_storyboarder.py` so:
   - Spoken node names (`FetchRepo`, `IdentifyAbstractions`, etc.) are always present on the diagram and animate on cue.
   - Code walkthroughs advance on clause-level `WordBoundary` cues instead of 4 coarse beats.
4. **Rebuild & verify `course.mp4`** across all scenes (Repo Card → Repo Tree → 6-Node System Map → File-by-File Walkthroughs → Setup/Contribute).
