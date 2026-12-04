import re
import tomllib
from pathlib import Path

import skillctl

ROOT = Path(__file__).resolve().parent.parent


def test_package_project_and_changelog_name_the_same_release() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.search(r"^## (\d+\.\d+\.\d+(?:rc\d+)?) ", changelog, re.MULTILINE)

    assert released is not None, "CHANGELOG.md has no released version"
    assert skillctl.__version__ == released[1]
    assert project["project"]["version"] == released[1]
