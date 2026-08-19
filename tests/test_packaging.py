import unittest
import tomllib
from pathlib import Path

from ladderctl.version import __version__


ROOT = Path(__file__).resolve().parents[1]


class PackagingTests(unittest.TestCase):
    def test_project_metadata_exposes_fixed_runner_entrypoint(self):
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

        self.assertEqual(metadata["project"]["name"], "cosmos-ladder-maintenance")
        self.assertEqual(metadata["project"]["version"], "6.0.0")
        self.assertEqual(metadata["project"]["version"], __version__)
        self.assertEqual(metadata["project"]["requires-python"], ">=3.11")
        self.assertEqual(
            metadata["project"]["scripts"]["cosmos-ladder-runner"],
            "ladderctl.__main__:main",
        )
        self.assertEqual(metadata["tool"]["setuptools"]["package-dir"][""], "src")


if __name__ == "__main__":
    unittest.main()
