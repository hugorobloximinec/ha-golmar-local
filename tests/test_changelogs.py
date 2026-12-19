"""Check that published versions have entries in their changelogs."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ChangelogTests(unittest.TestCase):
    def test_addon_version_has_changelog_entry(self):
        addon = ROOT / "golmar-local-cloud"
        config = (addon / "config.yaml").read_text(encoding="utf-8")
        version = re.search(r'^version:\s*["\']?([^"\'\s]+)', config, re.MULTILINE).group(1)
        changelog = (addon / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, rf"(?m)^## {re.escape(version)}\s*$")

    def test_integration_version_has_changelog_entry(self):
        manifest = ROOT / "custom_components" / "golmar_local" / "manifest.json"
        version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertRegex(changelog, rf"(?m)^## {re.escape(version)}\s*$")


if __name__ == "__main__":
    unittest.main()
