import json
import threading
import urllib.request
from pathlib import Path

from src.gui import create_server, list_courses, read_env_config, write_env_config


def test_env_config_roundtrip(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("UNRELATED=keep\nLLM_API_KEY=secret-1234567890\n", encoding="utf-8")

    write_env_config(
        {
            "base_url": "http://127.0.0.1:31415/v1",
            "model": "openai/claude-sonnet-4-5",
            "fallback_models": "openai/claude-opus-4-5",
            "api_key": "",
        },
        env_path=env_file,
    )
    text = env_file.read_text(encoding="utf-8")
    assert "UNRELATED=keep" in text
    assert "LLM_API_KEY=secret-1234567890" in text

    cfg = read_env_config(env_path=env_file)
    assert cfg["base_url"] == "http://127.0.0.1:31415/v1"
    assert cfg["model"] == "openai/claude-sonnet-4-5"
    assert cfg["has_api_key"] is True
    assert "secret-1234567890" not in cfg["api_key_preview"]


def test_gui_server_endpoints(tmp_path: Path) -> None:
    out_dir = tmp_path / "output" / "DemoRepo"
    (out_dir / "chapters").mkdir(parents=True)
    (out_dir / "companion_site").mkdir(parents=True)
    (out_dir / "course.mp4").write_bytes(b"0123456789abcdef")
    (out_dir / "companion_site" / "index.html").write_text("<h1>Demo</h1>", encoding="utf-8")

    server = create_server(host="127.0.0.1", port=0, root_dir=tmp_path)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
            assert r.status == 200
            assert b"RepoTutor Studio" in r.read()

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=5) as r:
            st = json.loads(r.read().decode("utf-8"))
            assert st["running"] is False

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/courses", timeout=5) as r:
            cs = json.loads(r.read().decode("utf-8"))
            assert len(cs["courses"]) == 1
            assert cs["courses"][0]["name"] == "DemoRepo"

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/video/DemoRepo/course.mp4",
            headers={"Range": "bytes=4-7"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            assert r.status == 206
            assert r.read() == b"4567"

        assert len(list_courses(tmp_path / "output")) == 1
    finally:
        server.shutdown()
        server.server_close()
