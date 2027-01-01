# Shown in docs/guides/agents.md

Output site/assets/recordings/skill.gif

Source docs/recordings/settings.tape
Set Height 440

# Write the instructions to an empty project
Hide
Type `cd $(mktemp -d) && clear`
Enter
Wait
Show

Sleep 500ms
Type "python -m anyall skill"
Sleep 300ms
Enter
Wait+Screen /Written to \.claude/
Sleep 2s

Type "grep '^#' .agents/skills/anyall/SKILL.md"
Sleep 300ms
Enter
Wait
Sleep 5s
