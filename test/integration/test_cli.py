"""Integration tests for CLI functionality."""

from importlib.metadata import entry_points
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, NamedTemporaryFile
from typing import Any
from unittest.mock import patch

from click.testing import CliRunner
import pytest

from normpic.cli import main
from test.helpers.layout import output_folders


class TestCLIConfigHandling:
    """Test CLI configuration loading and validation."""

    def test_cli_loads_default_config_file(self):
        """Should load config from ./config.json by default."""
        config_data = {
            "collection_name": "test-collection",
            "source_dir": "/tmp/nonexistent",
            "dest_dir": "/tmp/dest",
        }

        with TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            with patch(
                "normpic.model.config.Config.get_default_config_path",
                return_value=config_path,
            ):
                runner = CliRunner()
                result = runner.invoke(main, [])

                # Should fail due to source directory not existing, but config should load successfully
                assert "Source directory does not exist" in result.output
                assert result.exit_code == 1

    def test_cli_loads_custom_config_file(self):
        """Should load config from custom path when --config specified."""
        config_data = {
            "collection_name": "custom-collection",
            "source_dir": "/tmp/nonexistent",
            "dest_dir": "/tmp/dest",
        }

        with TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "custom.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            runner = CliRunner()
            result = runner.invoke(main, ["--config", str(config_path)])

            # Should fail due to source directory not existing, but custom config should load
            assert "Source directory does not exist" in result.output
            assert result.exit_code == 1

    def test_cli_handles_missing_config_file(self):
        """Should display error when config file doesn't exist."""
        runner = CliRunner()
        result = runner.invoke(main, ["--config", "/does/not/exist.json"])

        # Click handles this validation before our code runs
        assert "does not exist" in result.output
        assert result.exit_code == 2

    def test_cli_handles_invalid_json_config(self):
        """Should display error when config file has invalid JSON."""
        with NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"invalid": json}')
            config_path = Path(f.name)

        try:
            runner = CliRunner()
            result = runner.invoke(main, ["--config", str(config_path)])

            assert result.exit_code == 1
            # Should contain some kind of JSON error message
            assert "json" in result.output.lower() or "invalid" in result.output.lower()
        finally:
            config_path.unlink()

    def test_cli_handles_missing_required_config_fields(self):
        """Should display error when required config fields are missing."""
        config_data = {
            "collection_name": "test"
            # Missing source_dir and dest_dir
        }

        with NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(config_data, f)
            config_path = Path(f.name)

        try:
            runner = CliRunner()
            result = runner.invoke(main, ["--config", str(config_path)])

            assert "Missing required configuration fields" in result.output
            assert result.exit_code == 1
        finally:
            config_path.unlink()


class TestCLIConfigSources:
    """Test where the command takes its settings from, and which source wins."""

    @staticmethod
    def _write_config(work_dir: Path, collection_name: str) -> Path:
        """Write ./config.json with its own source, and return its dest."""
        source_dir = work_dir / "file_source"
        dest_dir = work_dir / "file_dest"
        source_dir.mkdir()
        config_data = {
            "collection_name": collection_name,
            "source_dir": str(source_dir),
            "dest_dir": str(dest_dir),
        }
        (work_dir / "config.json").write_text(json.dumps(config_data))
        return dest_dir

    @staticmethod
    def _set_env(
        monkeypatch: pytest.MonkeyPatch, work_dir: Path, collection_name: str
    ) -> Path:
        """Set the three variables with their own source, and return the dest."""
        source_dir = work_dir / "env_source"
        dest_dir = work_dir / "env_dest"
        source_dir.mkdir()
        monkeypatch.setenv("NORMPIC_SOURCE_DIR", str(source_dir))
        monkeypatch.setenv("NORMPIC_DEST_DIR", str(dest_dir))
        monkeypatch.setenv("NORMPIC_COLLECTION_NAME", collection_name)
        return dest_dir

    @staticmethod
    def _run_and_read_name(args: list[str], dest_dir: Path) -> str:
        """Run the command and return collection_name from its manifest."""
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output
        manifest = json.loads((dest_dir / "original" / "manifest.json").read_text())
        return manifest["collection_name"]

    def test_config_file_alone_supplies_settings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should take every setting from ./config.json with no variables set."""
        monkeypatch.chdir(tmp_path)
        dest_dir = self._write_config(tmp_path, "file-collection")

        assert self._run_and_read_name([], dest_dir) == "file-collection"

    def test_env_vars_alone_supply_settings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should take every setting from NORMPIC_* with no config file."""
        monkeypatch.chdir(tmp_path)
        dest_dir = self._set_env(monkeypatch, tmp_path, "env-collection")

        assert not (tmp_path / "config.json").exists()
        assert self._run_and_read_name([], dest_dir) == "env-collection"

    def test_flag_beats_env_var_and_env_var_beats_config_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        """Should rank a flag over a variable, and a variable over the file."""
        monkeypatch.chdir(tmp_path)
        self._write_config(tmp_path, "file-collection")
        dest_dir = self._set_env(monkeypatch, tmp_path, "env-collection")

        assert self._run_and_read_name([], dest_dir) == "env-collection"

        args = ["--collection-name", "flag-collection"]
        assert self._run_and_read_name(args, dest_dir) == "flag-collection"


class TestCLIFlags:
    """Test CLI flag functionality."""

    def test_verbose_flag_shows_additional_output(self):
        """Should show additional output when --verbose flag is used."""
        with TemporaryDirectory() as temp_dir:
            source_dir = Path(temp_dir) / "source"
            source_dir.mkdir()  # Create the source directory so validation passes

            config_data = {
                "collection_name": "test-collection",
                "source_dir": str(source_dir),
                "dest_dir": str(Path(temp_dir) / "dest"),
            }

            config_path = Path(temp_dir) / "config.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            runner = CliRunner()
            result = runner.invoke(main, ["--config", str(config_path), "--verbose"])

            # Verbose should show config loading and source/dest info
            assert "Loading configuration from:" in result.output
            assert "Source directory:" in result.output
            assert "Destination directory:" in result.output
            assert "Collection:" in result.output

    def test_dry_run_flag_shows_dry_run_message(self):
        """Should show dry run message when --dry-run flag is used."""
        with TemporaryDirectory() as temp_dir:
            source_dir = Path(temp_dir) / "source"
            source_dir.mkdir()  # Create the source directory so validation passes

            config_data = {
                "collection_name": "test-collection",
                "source_dir": str(source_dir),
                "dest_dir": str(Path(temp_dir) / "dest"),
            }

            config_path = Path(temp_dir) / "config.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            runner = CliRunner()
            result = runner.invoke(
                main, ["--config", str(config_path), "--dry-run", "--verbose"]
            )

            assert "DRY RUN MODE - no symlinks will be created" in result.output

    def test_force_flag_overrides_config(self):
        """Should override config.force_reprocess when --force flag is used."""
        # This test verifies the flag is passed through - actual force behavior
        # would be tested in photo_manager tests
        config_data = {
            "collection_name": "test-collection",
            "source_dir": "/tmp/nonexistent",
            "dest_dir": "/tmp/dest",
            "force_reprocess": False,
        }

        with NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(config_data, f)
            config_path = Path(f.name)

        try:
            runner = CliRunner()
            # Just verify the flag doesn't cause errors - actual force logic is in photo_manager
            result = runner.invoke(main, ["--config", str(config_path), "--force"])

            # Should still fail on missing source directory
            assert "Source directory does not exist" in result.output
            assert result.exit_code == 1
        finally:
            config_path.unlink()


class TestCLIIntegrationWithPhotoManager:
    """Test CLI integration with photo processing."""

    def test_cli_processes_photos_successfully(self):
        """Should process photos and display summary when everything is configured correctly."""
        with TemporaryDirectory() as temp_dir:
            source_dir = Path(temp_dir) / "source"
            dest_dir = Path(temp_dir) / "dest"
            source_dir.mkdir()

            # Create a test image file (empty file with .jpg extension)
            test_image = source_dir / "test.jpg"
            test_image.touch()

            config_data = {
                "collection_name": "test-collection",
                "source_dir": str(source_dir),
                "dest_dir": str(dest_dir),
                "collection_description": "Test collection",
            }

            config_path = Path(temp_dir) / "config.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            runner = CliRunner()
            result = runner.invoke(main, ["--config", str(config_path)])

            # Should process successfully and show summary
            assert result.exit_code == 0
            assert "Processed 1 pics" in result.output
            assert (
                "0 warnings" in result.output
            )  # TODO: Update when warnings are implemented
            assert (
                "0 errors" in result.output
            )  # TODO: Update when errors are implemented

            # Should create manifest file
            assert (dest_dir / "original" / "manifest.json").exists()

    def test_cli_dry_run_creates_dryrun_manifest(self):
        """Should create .dryrun.json manifest file in dry-run mode."""
        with TemporaryDirectory() as temp_dir:
            source_dir = Path(temp_dir) / "source"
            dest_dir = Path(temp_dir) / "dest"
            source_dir.mkdir()

            # Create a test image file
            test_image = source_dir / "test.jpg"
            test_image.touch()

            config_data = {
                "collection_name": "test-collection",
                "source_dir": str(source_dir),
                "dest_dir": str(dest_dir),
            }

            config_path = Path(temp_dir) / "config.json"
            with open(config_path, "w") as f:
                json.dump(config_data, f)

            runner = CliRunner()
            result = runner.invoke(
                main, ["--config", str(config_path), "--dry-run", "--verbose"]
            )

            assert result.exit_code == 0
            assert "Processed 1 pics" in result.output
            assert "manifest.dryrun.json" in result.output

            # Should create dry-run manifest, not regular manifest
            assert (dest_dir / "original" / "manifest.dryrun.json").exists()
            assert not (dest_dir / "original" / "manifest.json").exists()

    @pytest.fixture
    def leftover_args(self, tmp_path: Path) -> list[str]:
        """Return arguments for an output folder with two leftover links."""
        source_dir = tmp_path / "source"
        source_dir.mkdir()
        collection_dir, original_dir = output_folders(tmp_path)
        for name in ("old-b.jpg", "old-a.jpg"):
            (original_dir / name).symlink_to(tmp_path / "gone.jpg")
        args = ["--source-dir", str(source_dir), "--dest-dir", str(collection_dir)]
        return [*args, "--collection-name", "test"]

    @staticmethod
    def _printed_lines(args: list[str]) -> list[str]:
        """Run the command and return the lines it printed."""
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output
        return result.output.splitlines()

    def test_cli_reports_removed_links(self, leftover_args: list[str]):
        """Should print how many links went, and nothing when none are left."""
        summary = "Processed 0 pics, 0 warnings, 0 errors"

        assert self._printed_lines(leftover_args) == [
            summary,
            "Removed 2 leftover links",
        ]
        assert self._printed_lines(leftover_args) == [summary]

    def test_cli_reports_links_a_dry_run_would_remove(self, leftover_args: list[str]):
        """Should print how many links a normal run would remove."""
        assert self._printed_lines([*leftover_args, "--dry-run"]) == [
            "Processed 0 pics, 0 warnings, 0 errors",
            "Would remove 2 leftover links",
        ]

    @pytest.mark.parametrize(
        "flags, line",
        [
            ((), "Removed 2 leftover links"),
            (("--dry-run",), "Would remove 2 leftover links"),
        ],
    )
    def test_cli_verbose_names_leftover_links(self, leftover_args, flags, line):
        """Should print each leftover filename below the line."""
        lines = self._printed_lines([*leftover_args, "--verbose", *flags])

        start = lines.index(line)
        names = ["  original/old-a.jpg", "  original/old-b.jpg"]
        assert lines[start + 1 : start + 3] == names

    def test_cli_help_displays_usage_information(self):
        """Should display help information when --help flag is used."""
        runner = CliRunner()
        result = runner.invoke(main, ["--help"])

        assert result.exit_code == 0
        assert "Organize and rename photo collections" in result.output
        assert "--config" in result.output
        assert "--dry-run" in result.output
        assert "--verbose" in result.output
        assert "--force" in result.output


class TestModuleInvocation:
    """Test that the CLI is reachable as an installed entry point."""

    def test_module_invocation_runs_cli(self):
        """python -m normpic must reach the CLI, not just import."""
        argv = [sys.executable, "-m", "normpic", "--help"]
        kwargs: dict[str, Any] = {"capture_output": True, "text": True}
        result = subprocess.run(argv, **kwargs)
        assert result.returncode == 0
        assert "Usage:" in result.stdout

    def test_console_script_entry_point_declared(self):
        """Distribution must expose a normpic executable."""
        scripts = entry_points(group="console_scripts")
        names = {ep.name: ep.value for ep in scripts}
        assert "normpic" in names
        assert names["normpic"] == "normpic.cli:main"
