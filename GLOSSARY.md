# agent-skills-platform

Repository of agent skills that are linted and evaluated.

## Language

**Audit target**:
A third-party directory examined before it is trusted: a skill, a plugin or an MCP server.
_Avoid_: candidate, scanned skill

**MCP server**:
A program or hosted service that gives an agent tools through the Model Context Protocol.
_Avoid_: plugin, connector

**MCP config**:
A declaration that tells an agent which MCP server to start or connect to, and how.
_Avoid_: manifest, MCP settings

**Configured MCP server**:
An MCP server declared in an MCP config on this machine, whether it is enabled or disabled.
_Avoid_: connected server, installed server

**Skill anatomy**:
The parts a skill's instructions are made of: its Steps and its Error recovery.
_Avoid_: skill structure, layout

**Step**:
One numbered objective in a skill's procedure, closed by an observable check.
_Avoid_: task, stage

**Error recovery**:
The part of a skill that pairs each known failure with what to change to fix it.
_Avoid_: troubleshooting, retry section
