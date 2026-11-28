"""SK010: marketplace entries and ``plugin.json`` agree on the plugin name."""

from collections.abc import Iterable

from skillctl.models import Finding, Plugin, Workspace


class MarketplaceRule:
    rule_id = "SK010"

    def check(self, workspace: Workspace) -> Iterable[Finding]:
        for plugin in workspace.plugins:
            yield from self._check_plugin(workspace, plugin)

    def _check_plugin(self, workspace: Workspace, plugin: Plugin) -> Iterable[Finding]:
        if plugin.manifest is None:
            yield Finding(
                plugin.manifest_path,
                1,
                self.rule_id,
                plugin.error or "invalid manifest",
            )
            return
        name = plugin.manifest.get("name")
        if not isinstance(name, str) or not name:
            yield Finding(
                plugin.manifest_path, 1, self.rule_id, "plugin.json needs a 'name'"
            )
            return
        market = workspace.marketplace
        if market is None:
            return
        entries = market.data.get("plugins")
        if not isinstance(entries, list):
            return
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            source = entry.get("source")
            if not isinstance(source, str):
                continue
            if (market.root / source).resolve() != plugin.directory.resolve():
                continue
            if entry.get("name") != name:
                yield Finding(
                    market.path,
                    1,
                    self.rule_id,
                    f"marketplace entry '{entry.get('name')}' differs from "
                    f"plugin.json name '{name}'",
                )
