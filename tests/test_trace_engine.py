# tests/test_trace_engine.py
"""Pytest tests for the Execution Trace Engine.

Covers normal multi-function tracing, secret redaction, event limit enforcement,
and provenance tag preservation.
"""

import os
import sys
import tempfile
import importlib.util
from pathlib import Path

import pytest
from src.trace import trace_callable, redact_value
from src.trace.models import TraceEvent, ExecutionTrace


def test_normal_multi_function_trace():
    """Test tracing a function that calls another function.

    Verifies correct event sequence, file paths, function names, line numbers,
    and return values are captured.
    """
    # Define a simple function hierarchy
    def inner(x: int) -> int:
        return x * 2

    def outer(y: int) -> int:
        result = inner(y)
        return result + 1

    # Create a temporary repo directory with a git commit for reproducibility
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        # Create dummy .git directory to satisfy repo detection
        (repo_root / ".git").mkdir()
        # Write the functions to a file
        test_file = repo_root / "test_functions.py"
        test_file.write_text(
            "def inner(x: int) -> int:\n"
            "    return x * 2\n\n"
            "def outer(y: int) -> int:\n"
            "    result = inner(y)\n"
            "    return result + 1\n",
            encoding="utf-8",
        )
        spec = importlib.util.spec_from_file_location("test_functions", test_file)
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)
        # Change working directory to repo root for consistent file paths
        original_cwd = os.getcwd()
        os.chdir(repo_root)
        try:
            # Trace the outer function loaded from repo_root
            trace = trace_callable(
                mod.outer,
                args=(5,),
                repo_root=str(repo_root),
                max_events=10,
                timeout_sec=5.0,
                provenance="test_derived",
            )
            # Verify trace structure
            assert isinstance(trace, ExecutionTrace)
            assert trace.provenance == "test_derived"
            assert trace.repo_commit_or_hash != "unknown"
            # Expect call events: outer call, inner call, inner return, outer return
            assert len(trace.events) == 4
            events = trace.events
            # Outer call (event 1)
            assert events[0].event_type == "call"
            assert events[0].func_name == "outer"
            assert "test_functions.py" in events[0].file_path
            # Inner call (event 2)
            assert events[1].event_type == "call"
            assert events[1].func_name == "inner"
            # Inner return (event 3)
            assert events[2].event_type == "return"
            assert events[2].func_name == "inner"
            assert events[2].return_repr == "10"
            # Outer return (event 4)
            assert events[3].event_type == "return"
            assert events[3].func_name == "outer"
            assert events[3].return_repr == "11"
        finally:
            os.chdir(original_cwd)


def test_secret_redaction():
    """Test that sensitive values like API keys are redacted.

    Verifies that keys matching patterns or containing sensitive keywords
    are masked in the trace output.
    """
    def test_func(api_key: str, password: str) -> dict:
        return {"data": "value", "api_key": api_key, "pwd": password}

    test_key = "AB123CD456EF789GH012IJ345KL678MN901OP234QR567ST890UV123WX456YZ789"
    test_password = "MySecretPassword123!"

    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        (repo_root / ".git").mkdir()
        test_file = repo_root / "secret_test.py"
        test_file.write_text(
            "def test_func(api_key: str, password: str) -> dict:\n"
            '    return {"data": "value", "api_key": api_key, "pwd": password}\n',
            encoding="utf-8",
        )
        spec = importlib.util.spec_from_file_location("secret_test", test_file)
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)
        original_cwd = os.getcwd()
        os.chdir(repo_root)
        try:
            trace = trace_callable(
                mod.test_func,
                args=(test_key, test_password),
                repo_root=str(repo_root),
                max_events=10,
                provenance="test_derived",
            )
            # Find the call event
            call_event = next(e for e in trace.events if e.event_type == "call")
            locals_diff = call_event.locals_diff
            # Verify sensitive values are redacted
            assert "api_key" in locals_diff
            assert locals_diff["api_key"] == "<redacted api key>"
            assert "password" in locals_diff
            assert locals_diff["password"] == "<redacted secret>"
        finally:
            os.chdir(original_cwd)


def test_max_events_cap():
    """Test that the trace respects the max_events limit.

    Verifies that no more than the specified number of events are captured.
    """
    def chain(n: int) -> int:
        if n <= 1:
            return n
        return n + chain(n - 1)

    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        (repo_root / ".git").mkdir()
        test_file = repo_root / "chain.py"
        test_file.write_text(
            """
            def chain(n: int) -> int:
                if n <= 1:
                    return n
                return n + chain(n - 1)
            """
        )
        original_cwd = os.getcwd()
        os.chdir(repo_root)
        try:
            # Set a low max_events limit to capture only part of the recursion
            trace = trace_callable(
                chain,
                args=(5,),
                repo_root=str(repo_root),
                max_events=3,
                provenance="test_derived",
            )
            # Should capture at most 3 events (call, recursive call, maybe base case)
            assert len(trace.events) <= 3
        finally:
            os.chdir(original_cwd)


def test_provenance_preservation():
    """Test that provenance tag is preserved through the trace.

    Verifies that the specified provenance value is stored in the final
    ExecutionTrace object.
    """
    def simple() -> str:
        return "hello"

    with tempfile.TemporaryDirectory() as tmpdir:
        repo_root = Path(tmpdir)
        (repo_root / ".git").mkdir()
        test_file = repo_root / "simple.py"
        test_file.write_text(
            """
            def simple() -> str:
                return "hello"
            """
        )
        original_cwd = os.getcwd()
        os.chdir(repo_root)
        try:
            for provenance in ["observed", "test_derived", "static_inference", "illustrative"]:
                trace = trace_callable(
                    simple,
                    repo_root=str(repo_root),
                    provenance=provenance,
                )
                assert trace.provenance == provenance
        finally:
            os.chdir(original_cwd)


def test_redactor_direct_usage():
    """Test the redactor function directly.
    """
    # Test various sensitive patterns
    assert redact_value("api_key", "AB123CD456EF789GH012IJ345KL678MN901OP234QR567ST890UV123WX456YZ789") == "<redacted api key>"
    assert redact_value("token", "ghp_1234567890abcdef1234567890abcdef12345678") == "<redacted token>"
    assert redact_value("password", "MySecretPassword123!") == "<redacted secret>"
    # Test non-sensitive values
    assert redact_value("value", "public_value") == "public_value"
    # Test truncation on a non-sensitive key with spaces (not an alphanumeric token)
    long_str = "word " * 60
    res = redact_value("long_text", long_str)
    assert "..." in res and len(res) < len(long_str)
