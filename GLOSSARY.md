# agent-skills-platform

Repository of agent skills that are linted and evaluated.

## Language

**Skill anatomy**:
The parts a skill's instructions are made of: its Steps and its Error recovery.
_Avoid_: skill structure, layout

**Step**:
One numbered objective in a skill's procedure, closed by an observable check.
_Avoid_: task, stage

**Error recovery**:
The part of a skill that pairs each known failure with what to change to fix it.
_Avoid_: troubleshooting, retry section
