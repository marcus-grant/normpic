"""Helpers for tests that run real git."""

from pathlib import Path
import subprocess


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command in cwd and capture its output, whatever it returns."""
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True)


def git(repo: Path, *args: str) -> str:
    """Run git in repo, require success, and return its output."""
    result = run(["git", *args], repo)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def head(repo: Path) -> str:
    """Return the commit that HEAD points at."""
    return git(repo, "rev-parse", "HEAD")
