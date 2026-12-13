"""
RepoTutor Cross-Platform Studio GUI
-----------------------------------
Zero-dependency local web studio that runs identically on Windows, Linux, and macOS.
Launch with: python -m src.gui
"""

from __future__ import annotations

import json
import mimetypes
import os
import platform
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

from dotenv import dotenv_values

ROOT_DIR = Path(__file__).resolve().parent.parent
UI_HTML_PATH = Path(__file__).resolve().parent / "gui_ui.html"
ENV_PATH = ROOT_DIR / ".env"

_PHASE_RE = re.compile(r"Phase\s+(\d+[A-Za-z]?)\b", re.IGNORECASE)


class JobManager:
    """Thread-safe manager for a single background RepoTutor CLI subprocess."""

    def __init__(self, root_dir: Path = ROOT_DIR) -> None:
        self.root_dir = root_dir
        self._lock = threading.Lock()
        self.proc: Optional[subprocess.Popen[str]] = None
        self.repo: str = ""
        self.output_dir: str = "output"
        self.phase: Optional[str] = None
        self.exit_code: Optional[int] = None
        self.logs: list[str] = []

    def is_running(self) -> bool:
        with self._lock:
            return self.proc is not None and self.proc.poll() is None

    def status(self) -> dict[str, Any]:
        with self._lock:
            running = self.proc is not None and self.proc.poll() is None
            if self.proc is not None and not running and self.exit_code is None:
                self.exit_code = self.proc.returncode
            return {
                "running": running,
                "pid": self.proc.pid if running and self.proc else None,
                "repo": self.repo,
                "output_dir": self.output_dir,
                "phase": self.phase,
                "exit_code": self.exit_code,
                "platform": f"{platform.system()} ({platform.machine()})",
                "logs": list(self.logs[-400:]),
            }

    def start(
        self,
        repo: str,
        max_chapters: int = 4,
        output_dir: str = "output",
        skip_vlm: bool = False,
        no_llm: bool = False,
        full_course: bool = False,
        quality: str = "balanced",
    ) -> None:
        with self._lock:
            if self.proc is not None and self.proc.poll() is None:
                raise RuntimeError("A generation job is already running.")
            self.repo = repo
            self.output_dir = output_dir
            self.phase = "2"
            self.exit_code = None
            self.logs = [f"$ {sys.executable} -m src.cli {repo} --max-chapters {max_chapters}"]

            cmd = [
                sys.executable,
                "-u",
                "-m",
                "src.cli",
                repo,
                "--max-chapters",
                str(max(1, int(max_chapters))),
                "--output-dir",
                output_dir,
            ]
            if skip_vlm:
                cmd.append("--skip-vlm")
            if no_llm:
                cmd.append("--no-llm")
            if full_course:
                cmd.append("--full-course")
            if quality in ("preview", "balanced", "studio"):
                cmd.extend(["--quality", quality])

            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(self.root_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
            )
            threading.Thread(target=self._reader_loop, args=(self.proc,), daemon=True).start()

    def _reader_loop(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.rstrip("\r\n")
            with self._lock:
                self.logs.append(line)
                if len(self.logs) > 2000:
                    self.logs = self.logs[-1500:]
                m = _PHASE_RE.search(line)
                if m:
                    self.phase = m.group(1).lower()
        code = proc.wait()
        with self._lock:
            self.exit_code = code
            self.logs.append(f"[Process exited with code {code}]")

    def cancel(self) -> bool:
        with self._lock:
            if self.proc is None or self.proc.poll() is not None:
                return False
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.exit_code = self.proc.returncode
            self.logs.append("[Stopped by user]")
            return True


def read_env_config(env_path: Path = ENV_PATH) -> dict[str, Any]:
    """Read non-secret LLM configuration from .env."""
    vals = dotenv_values(env_path) if env_path.is_file() else {}
    api_key = str(vals.get("LLM_API_KEY") or os.getenv("LLM_API_KEY") or "")
    preview = f"{api_key[:6]}...{api_key[-4:]}" if len(api_key) > 10 else ("set" if api_key else "")
    return {
        "base_url": str(vals.get("LLM_BASE_URL") or os.getenv("LLM_BASE_URL") or ""),
        "model": str(vals.get("LLM_MODEL") or os.getenv("LLM_MODEL") or ""),
        "fallback_models": str(vals.get("LLM_FALLBACK_MODELS") or os.getenv("LLM_FALLBACK_MODELS") or ""),
        "has_api_key": bool(api_key),
        "api_key_preview": preview,
    }


def write_env_config(updates: dict[str, str], env_path: Path = ENV_PATH) -> None:
    """Safely update LLM_* keys in .env while preserving unrelated entries."""
    mapping = {
        "LLM_BASE_URL": updates.get("base_url", ""),
        "LLM_MODEL": updates.get("model", ""),
        "LLM_FALLBACK_MODELS": updates.get("fallback_models", ""),
    }
    if updates.get("api_key"):
        mapping["LLM_API_KEY"] = updates["api_key"]

    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    seen: set[str] = set()
    out_lines: list[str] = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in mapping:
            out_lines.append(f"{key}={mapping[key]}")
            seen.add(key)
        else:
            out_lines.append(line)
    for key, val in mapping.items():
        if key not in seen and val:
            out_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def list_courses(output_root: Path) -> list[dict[str, Any]]:
    """Discover generated courses under output_root."""
    if not output_root.is_dir():
        return []
    courses: list[dict[str, Any]] = []
    for entry in sorted(output_root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_dir():
            continue
        course_mp4 = entry / "course.mp4"
        companion = entry / "companion_site" / "index.html"
        chapters_dir = entry / "chapters"
        chapters = len(list(chapters_dir.glob("*.mp4"))) if chapters_dir.is_dir() else 0
        if not course_mp4.is_file() and chapters == 0 and not companion.is_file():
            continue
        courses.append({
            "name": entry.name,
            "path": str(entry.resolve()),
            "has_video": course_mp4.is_file(),
            "video_rel": f"{entry.name}/course.mp4",
            "has_companion": companion.is_file(),
            "chapters": chapters,
        })
    return courses


def open_folder_native(target: Path) -> None:
    """Open a folder in the OS file explorer (Windows, macOS, Linux)."""
    if not target.exists():
        raise FileNotFoundError(str(target))
    sys_name = platform.system()
    if sys_name == "Windows":
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys_name == "Darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


def make_handler(manager: JobManager, root_dir: Path = ROOT_DIR) -> type[BaseHTTPRequestHandler]:
    """Create a request handler bound to a JobManager instance."""

    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _safe_under(self, base: Path, rel: str) -> Optional[Path]:
            cleaned = urllib.parse.unquote(rel).lstrip("/")
            candidate = (base / cleaned).resolve()
            base_res = base.resolve()
            if candidate == base_res or base_res in candidate.parents:
                return candidate
            return None

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                html = UI_HTML_PATH.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if path == "/api/status":
                self._send_json(200, manager.status())
                return

            if path == "/api/config":
                self._send_json(200, read_env_config(root_dir / ".env"))
                return

            if path == "/api/models":
                cfg = read_env_config(root_dir / ".env")
                base = cfg["base_url"].rstrip("/")
                if not base:
                    self._send_json(200, {"models": [], "error": "No Base URL configured"})
                    return
                vals = dotenv_values(root_dir / ".env") if (root_dir / ".env").is_file() else {}
                key = str(vals.get("LLM_API_KEY") or os.getenv("LLM_API_KEY") or "")
                try:
                    req = urllib.request.Request(
                        f"{base}/models",
                        headers={"Authorization": f"Bearer {key}"} if key else {},
                    )
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    models = [m.get("id") for m in data.get("data", []) if m.get("id")]
                    self._send_json(200, {"models": models})
                except Exception as exc:
                    self._send_json(200, {"models": [], "error": str(exc)})
                return

            if path == "/api/courses":
                qs = urllib.parse.parse_qs(parsed.query)
                out_dir = qs.get("output_dir", ["output"])[0]
                target = (root_dir / out_dir) if not Path(out_dir).is_absolute() else Path(out_dir)
                self._send_json(200, {"courses": list_courses(target)})
                return

            if path.startswith("/video/"):
                out_base = root_dir / (manager.output_dir or "output")
                target = self._safe_under(out_base, path[len("/video/"):])
                if not target or not target.is_file():
                    self.send_error(404)
                    return
                self._serve_file_with_range(target, "video/mp4")
                return

            if path.startswith("/companion/"):
                rel = path[len("/companion/"):]
                parts = rel.split("/", 1)
                if len(parts) < 2:
                    self.send_error(404)
                    return
                comp_base = root_dir / (manager.output_dir or "output") / parts[0] / "companion_site"
                target = self._safe_under(comp_base, parts[1])
                if not target or not target.is_file():
                    self.send_error(404)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self.send_error(404)

        def _serve_file_with_range(self, target: Path, content_type: str) -> None:
            size = target.stat().st_size
            range_hdr = self.headers.get("Range")
            if range_hdr and range_hdr.startswith("bytes="):
                spec = range_hdr[6:].split(",")[0].strip()
                start_s, end_s = spec.split("-", 1)
                start = int(start_s) if start_s else 0
                end = int(end_s) if end_s else size - 1
                end = min(end, size - 1)
                length = max(0, end - start + 1)
                self.send_response(206)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                with target.open("rb") as fh:
                    fh.seek(start)
                    self.wfile.write(fh.read(length))
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with target.open("rb") as fh:
                while chunk := fh.read(65536):
                    self.wfile.write(chunk)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if path == "/api/generate":
                data = self._read_json()
                repo = str(data.get("repo") or "").strip()
                if not repo:
                    self._send_json(400, {"error": "Repository URL or path is required."})
                    return
                try:
                    manager.start(
                        max_chapters=int(data.get("max_chapters") or 4),
                        output_dir=str(data.get("output_dir") or "output").strip() or "output",
                        skip_vlm=bool(data.get("skip_vlm")),
                        no_llm=bool(data.get("no_llm")),
                        full_course=bool(data.get("full_course")),
                        quality=str(data.get("quality") or "balanced"),
                        mode=data.get("mode"),
                        trace_runtime=bool(data.get("trace_runtime", False)),
                        hybrid_manim=bool(data.get("hybrid_manim", False)),
                    )
                    self._send_json(200, {"ok": True})
                except Exception as exc:
                    self._send_json(409, {"error": str(exc)})
                return

            if path == "/api/cancel":
                self._send_json(200, {"cancelled": manager.cancel()})
                return

            if path == "/api/config":
                data = self._read_json()
                write_env_config(
                    {
                        "base_url": str(data.get("base_url") or ""),
                        "model": str(data.get("model") or ""),
                        "fallback_models": str(data.get("fallback_models") or ""),
                        "api_key": str(data.get("api_key") or ""),
                    },
                    root_dir / ".env",
                )
                self._send_json(200, {"ok": True})
                return

            if path == "/api/open-folder":
                data = self._read_json()
                try:
                    open_folder_native(Path(str(data.get("path") or "")))
                    self._send_json(200, {"ok": True})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            self.send_error(404)

    return StudioHandler


def create_server(host: str = "127.0.0.1", port: int = 8765, root_dir: Path = ROOT_DIR) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer bound to host:port (falling back to any free port if busy)."""
    manager = JobManager(root_dir=root_dir)
    handler = make_handler(manager, root_dir=root_dir)
    try:
        return ThreadingHTTPServer((host, port), handler)
    except OSError:
        return ThreadingHTTPServer((host, 0), handler)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="RepoTutor Cross-Platform Studio GUI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"RepoTutor Studio running at {url} (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down RepoTutor Studio...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
