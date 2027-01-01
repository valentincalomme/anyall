# Work with coding agents

An agent such as Claude Code, Codex or Cursor can write and measure checks for you, but it may not know anyall. The `skill` command writes instructions that tell it how to use anyall, when plain Python is better, and when to ask you first:

```console
$ python -m anyall skill
Written to .agents/skills/anyall/SKILL.md
Written to .claude/skills/anyall/SKILL.md
```

<img class="recording" src="../../assets/recordings/skill.gif" alt="A terminal that runs the command, and then lists the headings in the file that it wrote">

Both files are the same [Agent Skill](https://agentskills.io). Several agents share the first folder, and Claude Code reads the second. Run the command in the main folder of your repository, and commit the files.

They describe the version of anyall that you have, so run the command again after an update. It only replaces files that it wrote itself. If one of them is your own, or a link, nothing is written.

## What the agent is told

- To ask first whether anyall is needed, because most code doesn't need it
- How to define checks, and how to explain and measure them
- Which parts are [experimental](../stability.md)
- To ask you before it measures checks that call a paid API or a production database, uses self-tuning, or changes the order of checks that decide about access

This is the whole text. The tests run its example:

````markdown title="SKILL.md"
--8<-- "src/anyall/.agents/skills/anyall/SKILL.md"
````

## Another way to find it

If anyall is a dependency of your project, [Library Skills](https://library-skills.io) finds the instructions in the package. `uvx library-skills` makes links to the skills of all your packages at once. Use either that or `python -m anyall skill`, which refuses to write through such a link.

## Don't rely on it alone

An agent can overlook instructions. Look at each new order yourself, and run [`compare`](profile.md#confirm-the-saving) before you accept it for its speed.
