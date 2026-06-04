#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为实现后的文档同步收集只读上下文。"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable


DOC_FILE_NAMES = {
    "agents.md",
    "claude.md",
    "codex.md",
    "readme.md",
    "contributing.md",
    "architecture.md",
    "api.md",
}

DOC_DIR_MARKERS = {
    "doc",
    "docs",
    "documentation",
    ".github",
    "adr",
    "adrs",
    "decisions",
}

DOC_KEYWORDS = (
    "api",
    "adr",
    "agent",
    "architecture",
    "boundary",
    "business",
    "changelog",
    "claude",
    "codex",
    "contract",
    "design",
    "dev",
    "guide",
    "memory",
    "openapi",
    "plan",
    "readme",
    "spec",
    "standard",
    "troubleshoot",
    "开发",
    "规范",
    "接口",
    "设计",
    "边界",
    "说明",
    "注意",
    "架构",
    "规划",
)

SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "venv2",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
    "target",
    "chatchat_data2",
}


def run(cmd: list[str], cwd: Path) -> str:
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        return f"[缺少命令: {cmd[0]}]"

    output = result.stdout.strip()
    error = result.stderr.strip()
    if result.returncode != 0 and error:
        return f"[exit {result.returncode}] {error}"
    return output


def run_bytes(cmd: list[str], cwd: Path) -> bytes:
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return b""
    if result.returncode != 0:
        return b""
    return result.stdout


def git(args: list[str], cwd: Path) -> str:
    return run(["git", "-c", "core.quotePath=false", *args], cwd)


def git_bytes(args: list[str], cwd: Path) -> bytes:
    return run_bytes(["git", "-c", "core.quotePath=false", *args], cwd)


def strip_cwd_prefix(path: str, cwd: Path) -> str:
    git_root_text = git(["rev-parse", "--show-toplevel"], cwd)
    if not git_root_text or git_root_text.startswith("["):
        return path
    try:
        git_root = Path(git_root_text).resolve()
        prefix = cwd.relative_to(git_root).as_posix()
    except ValueError:
        return path
    if prefix and path.startswith(prefix + "/"):
        return path[len(prefix) + 1 :]
    return path


def git_status_paths(cwd: Path) -> list[dict[str, str]]:
    raw = git_bytes(["status", "--porcelain=v1", "-z", "--untracked-files=all", "--", "."], cwd)
    parts = [part for part in raw.decode("utf-8", errors="replace").split("\0") if part]
    results: list[dict[str, str]] = []
    index = 0
    while index < len(parts):
        record = parts[index]
        status = record[:2]
        path = record[3:] if len(record) > 3 else record
        if status[:1] in {"R", "C"} or status[1:2] in {"R", "C"}:
            index += 1
            if index < len(parts):
                path = f"{path} <- {parts[index]}"
        results.append({"status": status, "path": strip_cwd_prefix(path, cwd)})
        index += 1
    return results


def read_excerpt(path: Path, max_lines: int) -> list[str]:
    if not path.exists() or not path.is_file():
        return [f"[缺少文件: {path}]"]
    lines: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for index, line in enumerate(handle):
            if index >= max_lines:
                lines.append(f"... 已截断，仅保留前 {max_lines} 行")
                break
            lines.append(line.rstrip("\n"))
    return lines


def is_doc_candidate(path: Path, cwd: Path) -> bool:
    rel = path.relative_to(cwd)
    name = path.name.lower()
    rel_text = str(rel).lower()
    if name in DOC_FILE_NAMES:
        return True
    if path.suffix.lower() not in {".md", ".mdx", ".rst", ".txt", ".yaml", ".yml", ".json"}:
        return False
    return any(keyword in rel_text for keyword in DOC_KEYWORDS)


def doc_roots(cwd: Path) -> list[Path]:
    roots = [cwd]
    for child in cwd.iterdir():
        if not child.is_dir():
            continue
        name = child.name.lower()
        if name in SKIP_DIRS:
            continue
        if name in DOC_DIR_MARKERS or any(keyword in name for keyword in ("doc", "docs", "文档", "规划")):
            roots.append(child)
    return roots


def iter_files(root: Path) -> Iterable[Path]:
    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = [name for name in dir_names if name not in SKIP_DIRS]
        current = Path(current_root)
        for file_name in file_names:
            yield current / file_name


def find_doc_candidates(cwd: Path, limit: int) -> list[str]:
    seen: set[Path] = set()
    results: list[str] = []
    for root in doc_roots(cwd):
        depth_limited = root == cwd
        iterator = cwd.iterdir() if depth_limited else iter_files(root)
        for path in iterator:
            if not path.is_file():
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            if is_doc_candidate(path, cwd):
                seen.add(resolved)
                results.append(str(path.relative_to(cwd)))
                if len(results) >= limit:
                    return sorted(results)
    return sorted(results)


def trim_lines(text: str, max_lines: int) -> str:
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return text
    kept = lines[:max_lines]
    kept.append(f"... 已截断，仅保留前 {max_lines} 行")
    return "\n".join(kept)


def collect(args: argparse.Namespace) -> dict[str, object]:
    cwd = Path(args.cwd).resolve()
    spec_path = Path(args.spec).resolve() if args.spec else None
    plan_path = Path(args.plan).resolve() if args.plan else None

    return {
        "cwd": str(cwd),
        "branch": git(["branch", "--show-current"], cwd),
        "status": git(["status", "--short", "--", "."], cwd),
        "status_paths": git_status_paths(cwd),
        "tracked_diff_files": git(["diff", "--name-only", "--relative", "--", "."], cwd).splitlines(),
        "diff_stat": git(["diff", "--stat", "--relative", "--", "."], cwd),
        "diff_excerpt": trim_lines(git(["diff", "--relative", "--", "."], cwd), args.max_diff_lines),
        "spec": {
            "path": str(spec_path) if spec_path else None,
            "excerpt": read_excerpt(spec_path, args.artifact_lines) if spec_path else [],
        },
        "plan": {
            "path": str(plan_path) if plan_path else None,
            "excerpt": read_excerpt(plan_path, args.artifact_lines) if plan_path else [],
        },
        "doc_candidates": find_doc_candidates(cwd, args.doc_limit),
    }


def fenced(text: str) -> str:
    return f"```text\n{text or '[空]'}\n```"


def render_markdown(data: dict[str, object]) -> str:
    spec = data["spec"]  # type: ignore[index]
    plan = data["plan"]  # type: ignore[index]
    lines = [
        "# 文档同步上下文",
        "",
        "## 工作区",
        f"- cwd: `{data['cwd']}`",
        f"- branch: `{data['branch'] or '[未知]'}`",
        "",
        "## Git 状态",
        fenced(str(data["status"])),
        "",
        "## 状态路径",
    ]
    status_paths = data["status_paths"]
    if isinstance(status_paths, list) and status_paths:
        for item in status_paths:
            if isinstance(item, dict):
                lines.append(f"- `{item.get('status', '').strip() or '??'}` `{item.get('path', '')}`")
    else:
        lines.append("- [干净]")

    lines.extend(["", "## Diff 统计", fenced(str(data["diff_stat"]))])
    lines.extend(["", "## Diff 摘要", fenced(str(data["diff_excerpt"]))])

    for title, artifact in (("Spec 文档", spec), ("Plan 文档", plan)):
        if isinstance(artifact, dict) and artifact.get("path"):
            lines.extend(["", f"## {title}", f"- path: `{artifact['path']}`", ""])
            lines.extend(f"> {line}" for line in artifact.get("excerpt", []))

    lines.extend(["", "## 候选文档目标"])
    candidates = data["doc_candidates"]
    if isinstance(candidates, list) and candidates:
        lines.extend(f"- `{item}`" for item in candidates)
    else:
        lines.append("- [未找到]")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cwd", default=".", help="仓库/工作区目录")
    parser.add_argument("--spec", help="已完成的 design/spec 文档路径")
    parser.add_argument("--plan", help="已完成的 implementation plan/todo 文档路径")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--max-diff-lines", type=int, default=120)
    parser.add_argument("--artifact-lines", type=int, default=80)
    parser.add_argument("--doc-limit", type=int, default=200)
    args = parser.parse_args()

    data = collect(args)
    if args.format == "json":
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_markdown(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
