"""Thin wrapper: run `skillctl audit` with the given arguments.

Standard library only. The scan itself lives in the `skillctl` package; this
script exists so the skill can grant one narrow Bash pattern.
"""

import shutil

# Only used to run the local skillctl CLI with a fixed argument list.
import subprocess  # nosec B404
import sys
from collections.abc import Sequence

HINT = (
    "skillctl is not on PATH. Install it from the repository root with "
    "`uv tool install .` and try again."
)


def main(argv: Sequence[str]) -> int:
    skillctl = shutil.which("skillctl")
    if skillctl is None:
        print(HINT, file=sys.stderr)
        return 2
    # Fixed argument list, no shell; the arguments are data for skillctl.
    result = subprocess.run([skillctl, "audit", *argv], check=False)  # nosec B603
    return result.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
