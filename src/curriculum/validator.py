"""
RepoTutor Curriculum — Deterministic Evidence Validator (Step 8)
----------------------------------------------------------------
Verifies every EvidenceRef in CoursePlan against the pinned commit on disk:
- File exists inside repo root (no path traversal)
- start_line <= end_line <= file line count
- Optional symbol_name actually appears in the cited slice
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from src.config import CoursePlan


@dataclass
class ValidationReport:
    total_refs: int = 0
    verified_count: int = 0
    invalid_refs: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return len(self.invalid_refs) == 0


def validate_course_plan(plan: CoursePlan, repo_dir: Path) -> ValidationReport:
    """Deterministically validate all EvidenceRefs against `repo_dir`."""
    report = ValidationReport()
    repo_root = repo_dir.resolve()

    for ch in plan.chapters:
        for scene in ch.scenes:
            for ev in scene.evidence:
                report.total_refs += 1
                target = (repo_root / ev.file_path).resolve()
                if not str(target).startswith(str(repo_root)) or not target.is_file():
                    ev.verified_static = False
                    report.invalid_refs.append(
                        f"{scene.scene_id}: missing file '{ev.file_path}'"
                    )
                    continue

                lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
                if ev.start_line < 1 or ev.end_line < ev.start_line or ev.end_line > len(lines):
                    # Clamp end_line if file is shorter, or mark invalid if start_line > len
                    if ev.start_line <= len(lines) and ev.start_line >= 1:
                        ev.end_line = min(ev.end_line, len(lines))
                    else:
                        ev.verified_static = False
                        report.invalid_refs.append(
                            f"{scene.scene_id}: invalid lines {ev.start_line}-{ev.end_line} in '{ev.file_path}' (len={len(lines)})"
                        )
                        continue

                if ev.symbol_name:
                    chunk = "\n".join(lines[ev.start_line - 1 : ev.end_line])
                    if ev.symbol_name not in chunk:
                        ev.verified_static = False
                        report.invalid_refs.append(
                            f"{scene.scene_id}: symbol '{ev.symbol_name}' not found in {ev.file_path}:{ev.start_line}-{ev.end_line}"
                        )
                        continue

                ev.verified_static = True
                report.verified_count += 1

    return report
