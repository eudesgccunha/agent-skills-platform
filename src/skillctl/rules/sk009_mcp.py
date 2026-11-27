"""SK009: no ``.mcp.json`` in a skill or plugin."""

from collections.abc import Iterable
from pathlib import Path

from skillctl.models import Finding, Workspace


class McpRule:
    rule_id = "SK009"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        folders: list[Path] = [s.directory for s in workspace.skills]
        folders += [p.directory for p in workspace.plugins]
        for folder in dict.fromkeys(folders):
            path = folder / ".mcp.json"
            if path.exists():
                yield Finding(
                    path,
                    1,
                    self.rule_id,
                    "'.mcp.json' is not allowed in skills or plugins",
                )
