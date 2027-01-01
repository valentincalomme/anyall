---
render_macros: true
---

# Commands

{# The options come from src/anyall/__main__.py, so change their texts there. #}

`python -m anyall --help` lists the commands in your terminal, and `python -m anyall find --help` shows the options below.

| Exit code | What it means |
| --- | --- |
| 0 | The command did its work, also if it found nothing |
| 2 | The command itself is wrong, such as a path that doesn't exist |

## find

*[Experimental](../stability.md).*

Lists conditions in your code where the order of the checks may matter. It takes Python files and folders, reads the code and never runs it. [Move to checks](../guides/migrate.md#find-conditions-to-look-at) explains the report.

```bash
python -m anyall find src
```

{{ options("find") }}
