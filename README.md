# RepoTutor

**Turn any GitHub repository into a guided, narrated, animated learning course.**

RepoTutor combines deterministic static analysis (Tree-sitter + NetworkX PageRank), LLM co-design, **8 Remotion V2 animation primitives** (`repo_intro`, `arch_flow`, `sequence_flow`, `memory_state`, `magic_code`, `diff_evolution`, `execution_trace`, `terminal_demo`), **Edge TTS** word-level narration sync, optional **sandboxed runtime tracing** (`sys.monitoring`), optional **Manim** conceptual scenes, and an offline **HTML companion guide**.

---

## Prerequisites

- Python 3.11+ (3.12+ recommended for `sys.monitoring`)
- Node.js 20+ & `npm`
- `ffmpeg` / `ffprobe`
- *(Optional for `--hybrid-manim` / `--v1`)* `manim` + Cairo/Pango/LaTeX system libraries

---

## Installation

```bash
# 1. Create virtualenv & install Python dependencies
python3 -m venv .venv
.venv/bin/pip install -e ".[tts]"

# 2. Install Remotion dependencies
cd remotion && npm install && cd ..

# 3. Configure your LLM API (OpenAI-compatible / Groq / OpenRouter / Ollama)
cp .env.example .env
# Edit .env with LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
```

---

## All Run Modes

### 1. Quick Local Tour (Default, ~4–5 chapters)
```bash
PYTHONPATH=. .venv/bin/python -m src.cli https://github.com/AdityaPatra-dev/DeployHub --quality preview
```

### 2. Adaptive Curriculum Scopes (`--mode`)
| Mode | Scope | Best For |
| :--- | :--- | :--- |
| `--mode quick` | ~6 chapters | Fast overview of small/medium repos |
| `--mode complete` | ~14 chapters (PageRank-ranked + feature journey + per-file flows) | Serious walkthrough of core architecture |
| `--mode deep` | Full repo (AST-aligned function/class chunks, up to 40 files) | Long-form deep dives (pair with Kaggle for 1080p) |

Example (`complete` at 1080p):
```bash
PYTHONPATH=. .venv/bin/python -m src.cli https://github.com/AdityaPatra-dev/Novels-World \
  --mode complete \
  --quality balanced
```

### 3. Deterministic Offline Mode (`--no-llm`)
Skip all LLM calls and generate storyboards purely from Tree-sitter, NetworkX PageRank, and AST signals:
```bash
PYTHONPATH=. .venv/bin/python -m src.cli /path/to/local/repo --no-llm --quality preview
```

### 4. Grounded Runtime Tracing (`--trace-runtime`)
Execute Python entry points in an isolated subprocess (`sys.monitoring` + resource limits) to populate `MemoryStateScene` with real `observed` variable values and return objects:
```bash
PYTHONPATH=. .venv/bin/python -m src.cli /path/to/python/repo --trace-runtime --quality balanced
```

### 5. Hybrid Remotion + Manim (`--hybrid-manim`)
Keep Remotion V2 for code/architecture/sequence scenes while routing conceptual/math/algorithm scenes to Manim:
```bash
PYTHONPATH=. .venv/bin/python -m src.cli /path/to/ml-or-math-repo --hybrid-manim --quality balanced
```

### 6. Quality & Resume Flags
- `--quality preview` (1440x810, fast) | `balanced` (1920x1080, default) | `studio` (4K)
- `--concurrency 2` — Remotion browser render concurrency
- `--resume / --no-resume` — reuse unchanged rendered scene MP4s (default: `--resume`)

### 7. Web GUI
```bash
PYTHONPATH=. .venv/bin/python -m src.gui
```

---

## Long-Form Hybrid Kaggle Pipeline (1–2.5+ Hour 1080p Courses)

For large courses (`--mode deep`), split rendering across **2 parallel CPU Kaggle notebooks (0 GPU quota)** and **1 T4 GPU composition notebook**:

### Step 1 — Prepare `render_package/` Locally (With Live Progress)
```bash
PYTHONPATH=. .venv/bin/python -m src.cli https://github.com/AdityaPatra-dev/Novels-World \
  --mode deep \
  --quality balanced \
  --prepare-only
```
This runs ingestion, planning, LLM co-design, Edge TTS, 4-layer QA, Remotion bundling, and exports `output/Novels-World/render_package/`. At the end it prints the exact chapter split:
`Total chapters: N | Batch A: 1..N//2 | Batch B: N//2+1..N`

Zip `render_package/` and upload `render_package.zip` as a **Kaggle Dataset** (e.g. `novels-world-render-pkg`):
```bash
cd output/Novels-World && zip -r render_package.zip render_package/
```

### Step 2 — Run 2 Parallel CPU Notebooks (0 GPU Quota)
1. Open [`notebooks/kaggle_batch_cpu.ipynb`](notebooks/kaggle_batch_cpu.ipynb) in **two** Kaggle notebooks (`Batch-A` and `Batch-B`).
2. For both: set **Accelerator = None (CPU)**, **Internet = ON**, and attach your `novels-world-render-pkg` dataset.
3. In the Config cell:
   - **Notebook 1 (`Batch-A`):** `START_CHAPTER = 1`, `END_CHAPTER = N//2`
   - **Notebook 2 (`Batch-B`):** `START_CHAPTER = N//2 + 1`, `END_CHAPTER = N`
4. Click **Save Version → Save & Run All (Commit)** on both notebooks simultaneously.

### Step 3 — Compose Final `course.mp4` on T4 GPU
1. Open [`notebooks/kaggle_compose_gpu.ipynb`](notebooks/kaggle_compose_gpu.ipynb).
2. Set **Accelerator = GPU T4 x2** (or **GPU T4**) and **Internet = ON**.
3. Attach **3 inputs**: `novels-world-render-pkg` dataset + `Batch-A` notebook output + `Batch-B` notebook output.
4. Update the 3 slugs in the Config cell and click **Save Version → Save & Run All (Commit)**.
5. Download `/kaggle/working/course.mp4` from the Notebook Output tab.

---

## Outputs

Outputs are written to `output/<project_name>/`:
- `course.mp4` (final composed video with `FFMETADATA1` chapter markers)
- `chapters/` (per-chapter MP4s)
- `companion_site/index.html` (offline companion guide)
- `knowledge_base.json` & `course_plan.json`
- `render_package/` (portable, secret-free package when `--prepare-only` is used)
