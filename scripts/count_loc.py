"""Deterministic first-party LOC counter for RetailOS.

Counts non-empty, non-comment-only lines and blank/comment breakdown by
language and category, strictly excluding node_modules, .venv, dist, build,
and generated artifacts.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "htmlcov",
    "playwright-report",
    "test-results",
    ".vite",
}

EXCLUDED_FILES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
}

LANGUAGE_BY_EXT = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".js": "JavaScript",
    ".jsx": "JSX",
    ".css": "CSS",
    ".html": "HTML",
    ".sql": "SQL",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".md": "Markdown",
    ".json": "JSON",
    ".ini": "INI",
    ".toml": "TOML",
    ".sh": "Shell",
    ".ps1": "PowerShell",
}

COMMENT_PREFIXES = {
    ".py": ("#",),
    ".ts": ("//", "/*", "*"),
    ".tsx": ("//", "/*", "*"),
    ".js": ("//", "/*", "*"),
    ".jsx": ("//", "/*", "*"),
    ".css": ("/*", "*"),
    ".sql": ("--", "/*", "*"),
    ".yml": ("#",),
    ".yaml": ("#",),
    ".sh": ("#",),
    ".ps1": ("#",),
}


@dataclass
class LangStats:
    files: int = 0
    total_lines: int = 0
    blank_lines: int = 0
    comment_lines: int = 0
    code_lines: int = 0


def classify_category(rel_path: str) -> str:
    norm = rel_path.replace("\\", "/")
    if norm.startswith("backend/tests/") or "/tests/" in norm or norm.startswith("frontend/e2e/"):
        return "tests"
    if norm.startswith("backend/app/ml/") or norm.startswith("backend/app/analytics/"):
        return "analytics_ml"
    if norm.startswith("backend/"):
        return "backend"
    if norm.startswith("frontend/"):
        return "frontend"
    if norm.startswith("docs/"):
        return "docs"
    return "infra_scripts"


def count_repository_loc(root: Path) -> dict:
    by_lang: dict[str, LangStats] = defaultdict(LangStats)
    by_category: dict[str, int] = defaultdict(int)

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
        for fname in filenames:
            if fname in EXCLUDED_FILES:
                continue
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            lang = LANGUAGE_BY_EXT.get(ext)
            if not lang:
                continue
            rel = str(fpath.relative_to(root))
            stats = by_lang[lang]
            stats.files += 1
            prefixes = COMMENT_PREFIXES.get(ext, ())
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for raw_line in content.splitlines():
                stats.total_lines += 1
                stripped = raw_line.strip()
                if not stripped:
                    stats.blank_lines += 1
                elif prefixes and any(stripped.startswith(p) for p in prefixes):
                    stats.comment_lines += 1
                else:
                    stats.code_lines += 1
                    by_category[classify_category(rel)] += 1

    total_code = sum(s.code_lines for s in by_lang.values())
    total_files = sum(s.files for s in by_lang.values())
    return {
        "total_files": total_files,
        "total_code_lines": total_code,
        "by_category_code_lines": dict(sorted(by_category.items())),
        "by_language": {k: asdict(v) for k, v in sorted(by_lang.items())},
    }


if __name__ == "__main__":
    summary = count_repository_loc(Path(__file__).resolve().parents[1])
    print(json.dumps(summary, indent=2))
