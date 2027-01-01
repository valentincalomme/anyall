---
render_macros: true
---

# Commands

{# The options come from src/anyall/__main__.py, so change their texts there. #}

`python -m anyall --help` lists the commands in your terminal, and `python -m anyall find --help` shows the options of one.

| Exit code | What it means |
| --- | --- |
| 0 | The command did its work, also if it found nothing |
| 2 | The command itself is wrong, such as a path that doesn't exist, or a file that it refuses to replace |

## find

*[Experimental](../stability.md).*

Lists conditions in your code where the order of the checks may matter. It takes Python files and folders, reads the code and never runs it. [Move to checks](../guides/migrate.md#find-conditions-to-look-at) explains the report.

```bash
python -m anyall find src
```

{{ options("find") }}

## skill

Writes [instructions for coding agents](https://agentskills.io) to `.agents/skills/anyall` and `.claude/skills/anyall` in the current directory. Run it again after an update of anyall. It only replaces files that it wrote itself, and has no options. [Work with coding agents](../guides/agents.md) explains what they say.

```bash
python -m anyall skill
```
