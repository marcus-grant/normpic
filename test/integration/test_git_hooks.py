"""Integration tests for the git hooks and the recipe that installs them.

Only TestHooksInstalled looks at this repository, and it only reads.
Every other test runs real git in a temporary repository.
"""

import os
from pathlib import Path
import shlex
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOK_DIR = ROOT / "hook"

GOOD_MESSAGE = "Tst: Add a thing\n\n- One bullet\n  - Nested bullet\n"
SCISSORS = "# ------------------------ >8 ------------------------\n"

# The stub check records that it ran, and which git variables it saw.
MARKER = "check-ran"
STUB_CHECK = (
    "check:\n"
    f'    @echo "${{GIT_DIR-unset}} ${{GIT_INDEX_FILE-unset}}" > {MARKER}\n'
)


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


def install_hook(repo: Path, name: str) -> None:
    """Copy one real hook into repo, with its mode, and activate it."""
    (repo / "hook").mkdir()
    shutil.copy2(HOOK_DIR / name, repo / "hook" / name)
    git(repo, "config", "--local", "core.hooksPath", "hook")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a temporary repository on main with one commit and no hooks."""
    names = run(["git", "rev-parse", "--local-env-vars"], tmp_path).stdout
    for name in names.split():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "--initial-branch=main")
    git(path, "config", "--local", "user.name", "Test Author")
    git(path, "config", "--local", "user.email", "test@example.invalid")
    git(path, "commit", "--allow-empty", "-m", "Base")
    return path


class TestHooksInstalled:
    """Test that this clone runs the tracked hooks."""

    def test_active_hooks_folder_is_the_tracked_one(self):
        """Should resolve git's hooks folder to hook/ in this checkout."""
        hooks_path = git(ROOT, "rev-parse", "--git-path", "hooks")
        active = (ROOT / hooks_path).resolve()
        assert active == HOOK_DIR, "Git hooks are not installed: run `just setup`"

    def test_hook_files_exist_and_are_executable(self):
        """Should have both hooks, since git ignores a non-executable one."""
        for name in ("commit-msg", "pre-commit"):
            path = HOOK_DIR / name
            assert path.is_file(), f"{path} is missing"
            assert os.access(path, os.X_OK), f"{path} is not executable"


class TestSetupRecipe:
    """Test the recipe that activates the hooks."""

    def test_setup_sets_only_hooks_path_and_is_repeatable(self, repo: Path):
        """Should add core.hooksPath alone, and change nothing when rerun."""
        shutil.copy2(ROOT / "Justfile", repo / "Justfile")
        before = git(repo, "config", "--local", "--list").splitlines()

        first = run(["just", "setup"], repo)
        assert first.returncode == 0, first.stderr
        after = git(repo, "config", "--local", "--list").splitlines()
        assert sorted(after) == sorted([*before, "core.hookspath=hook"])

        config_text = (repo / ".git" / "config").read_text()
        second = run(["just", "setup"], repo)
        assert second.returncode == 0, second.stderr
        assert (repo / ".git" / "config").read_text() == config_text


class TestPreCommit:
    """Test the pre-commit hook against a stub check."""

    @staticmethod
    def _commit(repo: Path) -> subprocess.CompletedProcess[str]:
        """Try an empty commit."""
        return run(["git", "commit", "--allow-empty", "-m", "Try"], repo)

    def test_refuses_on_main_without_running_check(self, repo: Path):
        """Should refuse on main, say why, and never start the check."""
        (repo / "Justfile").write_text(STUB_CHECK)
        install_hook(repo, "pre-commit")
        before = head(repo)

        result = self._commit(repo)

        assert result.returncode != 0
        assert "main" in result.stderr
        assert head(repo) == before
        assert not (repo / MARKER).exists()

    def test_refuses_on_branch_when_check_fails(self, repo: Path):
        """Should refuse, with a message, when the check ran and failed."""
        (repo / "Justfile").write_text(STUB_CHECK + "    @exit 1\n")
        install_hook(repo, "pre-commit")
        git(repo, "switch", "-c", "tst/branch")
        before = head(repo)

        result = self._commit(repo)

        assert result.returncode != 0
        assert "`just check` failed" in result.stderr
        assert head(repo) == before
        assert (repo / MARKER).exists()

    @pytest.mark.parametrize(
        "switch_args", [["-c", "tst/branch"], ["--detach"]], ids=["branch", "detached"]
    )
    def test_accepts_when_check_passes(self, repo: Path, switch_args: list[str]):
        """Should commit on a branch and on a detached HEAD."""
        (repo / "Justfile").write_text(STUB_CHECK)
        install_hook(repo, "pre-commit")
        git(repo, "switch", *switch_args)
        before = head(repo)

        result = self._commit(repo)

        assert result.returncode == 0, result.stderr
        assert git(repo, "rev-parse", "HEAD^") == before
        assert (repo / MARKER).exists()

    def test_check_does_not_see_git_variables(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should clear git's variables, so a test cannot write to this repo."""
        (repo / "Justfile").write_text(STUB_CHECK)
        install_hook(repo, "pre-commit")
        git(repo, "switch", "-c", "tst/branch")
        before = head(repo)
        # Git does not always set GIT_DIR for hooks, so force it on.
        monkeypatch.setenv("GIT_DIR", str(repo / ".git"))

        result = self._commit(repo)

        assert result.returncode == 0, result.stderr
        assert git(repo, "rev-parse", "HEAD^") == before
        assert (repo / MARKER).read_text().split() == ["unset", "unset"]


class TestCommitMsg:
    """Test the commit-msg hook through an editor, as git runs it."""

    @staticmethod
    def _commit(
        repo: Path, monkeypatch: pytest.MonkeyPatch, message: str
    ) -> subprocess.CompletedProcess[str]:
        """Try an empty commit whose editor leaves exactly this message."""
        install_hook(repo, "commit-msg")
        message_file = repo / "message.txt"
        message_file.write_text(message)
        monkeypatch.setenv("GIT_EDITOR", f"cp {shlex.quote(str(message_file))}")
        # Verbose makes git itself cut the message at the scissors line.
        return run(["git", "commit", "--allow-empty", "--verbose"], repo)

    def test_refuses_badly_formed_message(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should refuse a title with no prefix."""
        before = head(repo)

        result = self._commit(repo, monkeypatch, "no prefix here\n")

        assert result.returncode != 0
        assert "Invalid commit message format" in result.stderr
        assert head(repo) == before

    @pytest.mark.parametrize(
        "ignored",
        [
            "",
            "\n# Please enter the commit message for your changes.\n#\n# On branch x\n",
            "\n" + SCISSORS + "# Do not modify the line above.\n"
            "diff --git a/x b/x\n+not a bullet\n+" + "x" * 80 + "\n",
        ],
        ids=["plain", "comments", "scissors"],
    )
    def test_accepts_good_message(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch, ignored: str
    ):
        """Should accept a good message, whatever git will strip after it."""
        before = head(repo)

        result = self._commit(repo, monkeypatch, GOOD_MESSAGE + ignored)

        assert result.returncode == 0, result.stderr
        assert git(repo, "rev-parse", "HEAD^") == before
        assert git(repo, "log", "-1", "--format=%B") == GOOD_MESSAGE.strip()

    def test_refuses_message_with_only_comments(
        self, repo: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should refuse as empty when only "#" lines are left."""
        before = head(repo)

        result = self._commit(repo, monkeypatch, "# One\n# Two\n")

        assert result.returncode != 0
        assert "Empty commit message" in result.stderr
        assert head(repo) == before
