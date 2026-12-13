"""
RepoTutor Premade Asset Library
-------------------------------
Resolves tech-stack names, file extensions, and concept keywords to curated SVG
assets in `assets/icons/` for both Manim (`SVGMobject`) and Remotion (`data:image/svg+xml`).
"""

from __future__ import annotations

import base64
import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ICONS_DIR = ROOT_DIR / "assets" / "icons"
DEVICON_DIR = ROOT_DIR / "third_party" / "devicon"

ALIASES = {
    # Languages & extensions
    "py": "python",
    "python3": "python",
    "ts": "typescript",
    "tsx": "react",
    "js": "javascript",
    "jsx": "react",
    "c++": "cplusplus",
    "cpp": "cplusplus",
    "cxx": "cplusplus",
    "cc": "cplusplus",
    "hpp": "cplusplus",
    "h": "c",
    "c#": "csharp",
    "cs": "csharp",
    "f#": "fsharp",
    "fs": "fsharp",
    "rb": "ruby",
    "rs": "rust",
    "kt": "kotlin",
    "kts": "kotlin",
    "pl": "perl",
    "pm": "perl",
    "ex": "elixir",
    "exs": "elixir",
    "erl": "erlang",
    "hs": "haskell",
    "lhs": "haskell",
    "clj": "clojure",
    "cljs": "clojure",
    "jl": "julia",
    "ml": "ocaml",
    "mli": "ocaml",
    "ps1": "powershell",
    "psm1": "powershell",
    "sh": "bash",
    "zsh": "bash",
    "fish": "bash",
    "shell": "bash",
    "md": "markdown",
    "mdx": "markdown",
    "yml": "yaml",
    "html": "html5",
    "htm": "html5",
    "css": "css3",
    "scss": "sass",
    "sol": "solidity",
    "objc": "objectivec",
    "objective-c": "objectivec",
    "golang": "go",
    "sql": "postgresql",
    # Frameworks, tools & infra
    "node": "nodejs",
    "postgres": "postgresql",
    "k8s": "kubernetes",
    "next": "nextjs",
    "nuxt": "nuxtjs",
    "vue": "vuejs",
    "tailwind": "tailwindcss",
    "dockerfile": "docker",
    "container": "docker",
    "image": "docker",
    "aws": "amazonwebservices",
    "gcp": "googlecloud",
    "tf": "terraform",
    "flow": "pipeline",
    "graph": "pipeline",
    "cli": "terminal",
}


@lru_cache(maxsize=1)
def _load_devicon_index() -> dict[str, Path]:
    """Index `third_party/devicon` icon names and altnames -> preferred SVG path."""
    index: dict[str, Path] = {}
    meta_path = DEVICON_DIR / "devicon.json"
    if not meta_path.is_file():
        return index
    try:
        entries = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return index
    for item in entries:
        name = str(item.get("name", "")).lower().strip()
        if not name:
            continue
        versions = item.get("versions", {}).get("svg", [])
        chosen: Optional[Path] = None
        for pref in ("original", "plain", "line", "original-wordmark", "plain-wordmark"):
            if pref in versions:
                cand = DEVICON_DIR / "icons" / name / f"{name}-{pref}.svg"
                if cand.is_file():
                    chosen = cand
                    break
        if not chosen and versions:
            cand = DEVICON_DIR / "icons" / name / f"{name}-{versions[0]}.svg"
            if cand.is_file():
                chosen = cand
        if not chosen:
            continue
        index[name] = chosen
        for alt in item.get("altnames", []):
            alt_key = str(alt).lower().strip()
            if alt_key and alt_key not in index:
                index[alt_key] = chosen
    return index


def _lookup_icon_key(key: str) -> Optional[Path]:
    if ICONS_DIR.is_dir():
        cand = ICONS_DIR / f"{key}.svg"
        if cand.is_file():
            return cand
    return _load_devicon_index().get(key)


def resolve_icon_path(name: str, default: str = "code") -> Optional[Path]:
    """Find best matching SVG icon path in `assets/icons/` or `third_party/devicon`."""
    norm = name.lower().strip()
    if norm in ALIASES:
        hit = _lookup_icon_key(ALIASES[norm])
        if hit:
            return hit
    direct = _lookup_icon_key(norm)
    if direct:
        return direct
    for token in norm.replace("/", " ").replace(".", " ").replace("_", " ").replace("-", " ").split():
        key = ALIASES.get(token, token)
        hit = _lookup_icon_key(key)
        if hit:
            return hit
    return _lookup_icon_key(default)


def resolve_icon_data_uri(name: str, default: str = "code") -> str:
    """Return base64 SVG data URI for Remotion <img> embedding."""
    p = resolve_icon_path(name, default=default)
    if not p:
        return ""
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"
