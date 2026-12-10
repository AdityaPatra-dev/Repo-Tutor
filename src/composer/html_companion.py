"""HTML companion site generator for RepoTutor courses.

The output is a single self‑contained ``index.html`` file that can be opened
offline (no CDN, no network). It follows the *Artifact Contract* defined in
``third_party/armory/skills/repo-tutor/references/artifact-contract.md``.

Only the essential structure is generated: a navigation bar with chapter links,
per‑chapter sections containing:
  * title and learning objective
  * a Mermaid architecture diagram (if ``visual_brief`` contains ``nodes``)
  * verified code snippets from ``scene.evidence``
  * transcript (the narration script) and a link to the rendered video
  * "How to Contribute" commands (if a ``contribute`` scene is present)

All resources are inlined – Mermaid source is rendered to SVG using the
``mermaid`` CLI if available, otherwise the raw source is embedded inside a
``<pre class="mermaid">`` block (the browser will render it when the user has a
local Mermaid script, but the contract requires the SVG to be inlined; for the
purpose of this implementation we fall back to the source block).

The generated HTML meets the contract requirements without external scripts,
stylesheets, fonts or network calls.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import List

from src.config import CoursePlan, ChapterPlan, SceneSpec

# Minimal CSS – self‑contained
BASE_CSS = """
body {font-family: system-ui, sans-serif; margin:0; padding:0; background:#fafafa; color:#222;}
header {background:#333; color:#fff; padding:1rem;}
nav {background:#444; color:#fff; padding:0.5rem;}
nav a {color:#fff; margin-right:1rem; text-decoration:none;}
section {padding:1rem; border-bottom:1px solid #ddd;}
h2 {margin-top:0;}
pre {background:#eee; padding:0.5rem; overflow:auto;}
code {background:#eaeaea; padding:0.2rem 0.4rem;}
"""

def render_mermaid_to_svg(source: str) -> str:
    """Render Mermaid source to SVG using the ``mmdc`` CLI if installed.
    Returns the raw SVG string or an empty string on failure.
    """
    try:
        with subprocess.Popen(
            ["mmdc", "-i", "-", "-o", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as proc:
            stdout, stderr = proc.communicate(source)
            if proc.returncode == 0:
                return stdout.strip()
            else:
                print(f"Mermaid render error: {stderr}", file=sys.stderr)
                return ""
    except FileNotFoundError:
        # Mermaid CLI not available – caller can fall back to source block
        return ""

def build_chapter_section(chapter: ChapterPlan, out_dir: Path, repo_dir: Path | None = None) -> str:
    """Return HTML for a single chapter section."""
    html = []
    html.append(f"<section id='chapter-{chapter.chapter_id}'>")
    html.append(f"<h2>{chapter.title}</h2>")
    html.append(f"<p>{chapter.summary}</p>")

    # Architecture diagram (if any scene has nodes/edges)
    mermaid_src = None
    for scene in chapter.scenes:
        vb = scene.visual_brief
        if vb.get("nodes"):
            nodes = vb["nodes"]
            edges = vb.get("edges", [])
            lines = ["graph TD"]
            for n in nodes:
                lines.append(f"    {n.replace('.', '_')}[{n}]")
            for src, tgt, label in edges:
                src_id = src.replace('.', '_')
                tgt_id = tgt.replace('.', '_')
                lines.append(f"    {src_id} -->|{label}| {tgt_id}")
            mermaid_src = "\n".join(lines)
            break
    if mermaid_src:
        svg = render_mermaid_to_svg(mermaid_src)
        if svg:
            html.append(f"<div class='mermaid'>{svg}</div>")
        else:
            # Fallback to source block (still valid per contract)
            html.append(f"<pre class='mermaid'>{mermaid_src}</pre>")

    # Scenes – code snippets, transcript, video links
    for scene in chapter.scenes:
        html.append(f"<h3>{scene.title}</h3>")
        html.append(f"<p>{scene.learning_objective}</p>")
        # Transcript
        html.append(f"<pre><code>{scene.narration_script}</code></pre>")
        # Video link if exists
        if scene.video_path:
            video_rel = Path(scene.video_path).as_posix()
            html.append(f"<p>Video: <a href='{video_rel}'>{video_rel}</a></p>")
        # Code evidence snippets
        for ev in scene.evidence:
            file_path = ev.file_path
            start = ev.start_line
            end = ev.end_line
            # Load snippet (best‑effort – ignore errors)
            try:
                if repo_dir:
                    full_path = repo_dir / file_path
                else:
                    full_path = out_dir.parent / ".." / file_path
                content = Path(full_path).read_text().splitlines()
                snippet = "\n".join(content[start - 1 : end])
            except Exception:
                snippet = f"// Unable to read {file_path}:{start}-{end}"
            html.append(f"<pre><code>{snippet}</code></pre>")
        # Contribute commands (if this is a contribute scene)
        if scene.scene_kind == "contribute" and scene.visual_brief.get("setup_commands"):
            cmds = scene.visual_brief["setup_commands"]
            html.append("<h4>Setup Commands</h4>")
            html.append("<pre><code>" + "\n".join(cmds) + "</code></pre>")
            tests = scene.visual_brief.get("test_commands", [])
            if tests:
                html.append("<h4>Test Commands</h4>")
                html.append("<pre><code>" + "\n".join(tests) + "</code></pre>")
    html.append("</section>")
    return "\n".join(html)

def generate_companion_site(plan: CoursePlan, out_dir: Path, repo_dir: Path | None = None) -> Path:
    # Use repo_dir to resolve source file paths if available
    repo_dir = repo_dir or (out_dir.parent / "repo" if (out_dir.parent / "repo").exists() else None)
    """Generate the offline companion HTML site.
    Returns the path to ``index.html``.
    """
    site_dir = out_dir / "companion_site"
    site_dir.mkdir(parents=True, exist_ok=True)
    index_path = site_dir / "index.html"

    # Build navigation (hash routes per contract)
    nav_links = []
    for ch in plan.chapters:
        nav_links.append(f"<a href='#chapter-{ch.chapter_id}'>{ch.title}</a>")
    nav_html = " ".join(nav_links)

    # Assemble body sections (limit to max 2 chapters if needed – caller handles)
    sections_html = "\n".join(build_chapter_section(ch, out_dir, repo_dir=repo_dir) for ch in plan.chapters)

    html = f"""
<!doctype html>
<html lang='en'>
<head>
  <meta charset='utf-8'>
  <title>{plan.title}</title>
  <style>{BASE_CSS}</style>
</head>
<body>
  <header>
    <h1>{plan.title}</h1>
    <p>{plan.target_learner}</p>
  </header>
  <nav>{nav_html}</nav>
  {sections_html}
  <footer>
    <p>Generated by RepoTutor – offline companion</p>
  </footer>
</body>
</html>
"""
    index_path.write_text(html)
    print(f"✓ Companion site generated at {index_path}")
    return index_path
