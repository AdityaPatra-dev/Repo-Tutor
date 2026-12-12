# %% [markdown]
# # RepoTutor Kaggle Render Worker (GPU T4 x2)
# 1. Enable **Internet = ON** and **Accelerator = GPU T4 x2** in Kaggle Settings.
# 2. Upload your `render_package/` (from `output/<project>/render_package`) as a Kaggle Dataset,
#    OR set `REPO_URL` below to run the full pipeline using a cloud API key in Kaggle Secrets.

# %% Cell 1: Install FFmpeg, Node.js 20, and Chromium dependencies
# !apt-get update -qq && apt-get install -y -qq ffmpeg nodejs npm \
#   libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 \
#   libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2

# %% Cell 2: Clone Repo-Tutor & install Python + Remotion dependencies
# !git clone https://github.com/AdityaPatra-dev/Repo-Tutor.git /kaggle/working/Repo-Tutor
# %cd /kaggle/working/Repo-Tutor
# !pip install -q -e ".[tts]"
# !cd remotion && npm install --silent

# %% Cell 3: Render from uploaded render_package (Hybrid Mode — zero API keys needed!)
from pathlib import Path
from src.composer.render_package import render_from_package

PACKAGE_DIR = Path("/kaggle/input/repotutor-render-package")  # update dataset slug if different
WORK_DIR = Path("/kaggle/working/render_job")

if PACKAGE_DIR.exists():
    import shutil
    shutil.copytree(PACKAGE_DIR, WORK_DIR, dirs_exist_ok=True)
    final_mp4 = render_from_package(WORK_DIR, quality="balanced", concurrency=2)
    print("Ready to download:", final_mp4)
else:
    print("Set PACKAGE_DIR to your uploaded Kaggle Dataset path, or run `python -m src.cli <repo_url>` directly.")
