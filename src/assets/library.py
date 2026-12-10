"""
RepoTutor Premade Asset Library
-------------------------------
Resolves tech-stack names, file extensions, and concept keywords to curated SVG
assets in `assets/icons/` for both Manim (`SVGMobject`) and Remotion (`data:image/svg+xml`).
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Optional

ICONS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "icons"

ALIASES = {
    "py": "python",
    "python3": "python",
    "ts": "typescript",
    "tsx": "react",
    "js": "javascript",
    "jsx": "react",
    "node": "nodejs",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "next": "nextjs",
    "tailwind": "tailwindcss",
    "dockerfile": "docker",
    "container": "docker",
    "image": "docker",
    "flow": "pipeline",
    "graph": "pipeline",
    "cli": "terminal",
    "shell": "terminal",
}


def resolve_icon_path(name: str, default: str = "code") -> Optional[Path]:
    """Find best matching SVG icon path in `assets/icons/`."""
    if not ICONS_DIR.is_dir():
        return None
    norm = name.lower().strip()
    # Direct token or alias match
    for token in norm.replace("/", " ").replace(".", " ").replace("_", " ").replace("-", " ").split():
        key = ALIASES.get(token, token)
        cand = ICONS_DIR / f"{key}.svg"
        if cand.is_file():
            return cand
    fallback = ICONS_DIR / f"{default}.svg"
    return fallback if fallback.is_file() else None


def resolve_icon_data_uri(name: str, default: str = "code") -> str:
    """Return base64 SVG data URI for Remotion <img> embedding."""
    p = resolve_icon_path(name, default=default)
    if not p:
        return ""
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"
