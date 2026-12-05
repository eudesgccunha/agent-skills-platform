# Changelog

All notable changes are listed here. The project follows [Semantic Versioning](https://semver.org) and [PEP 440](https://peps.python.org/pep-0440/) for pre-releases. Plugins carry their own version in `plugin.json`.

## Unreleased

### Added

- `skillctl audit --configured` judges the MCP servers configured in Claude Code and Claude Desktop, without starting them. Plugin `security` is 0.3.0.
- `skillctl audit` checks MCP servers: launch config (AU009), tool poisoning in server source (AU010), `package.json` install scripts (AU011), Windows payloads and clipboard writes (AU012).

### Changed

- The audit reads up to 5000 files. Inside `.git` it reads only `config` and live hooks.
- `--allow` cannot remove a `high` AU009 finding. The report title is `Audit:`.

## 0.1.0rc1 (pre-release, 2026-12-03)

First release candidate.

### Added

- Plugins `k8s` (skill `k8s-manifest`), `platform` (skill `log-papercut`) and `security` (skill `audit-skill`), each with eval cases, in a Claude Code marketplace.
- `skillctl lint` (rules SK001 to SK012) and `skillctl new`.
- `skillctl papercut`: list, group and promote recorded failures to draft eval cases.
- `skillctl telemetry`: local receiver and report for skill usage and cost.
- `skillctl audit`: static scan of a third-party skill directory.
- `skillctl ablate`: measures what each part of a skill is worth. A dry run by default; `--run` spends money.

### Changed

- Lint and ablation read the skill anatomy and the plugin layout through shared modules.
- The dry run and the run of an ablation come from one plan. The dry run honours `--only`.

### Fixed

- `skillctl ablate --run` no longer writes through a symlinked skill folder or file into the original skill; such a skill is refused.
- A papercut record of an unknown schema version is read with a warning.
