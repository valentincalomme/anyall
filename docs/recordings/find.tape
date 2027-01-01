# Shown in docs/guides/migrate.md

Output site/assets/recordings/find.gif

Source docs/recordings/settings.tape
Set Height 720

# Put the example in a project of its own
Hide
Type `project=$(mktemp -d) && mkdir $project/src && cp docs/recordings/shop.py $project/src && cd $project && clear`
Enter
Wait
Show

Sleep 500ms
Type "cat src/shop.py"
Sleep 300ms
Enter
Wait
Sleep 4s

Hide
Type "clear"
Enter
Wait
Show

Type "python -m anyall find src"
Sleep 300ms
Enter
Wait+Screen /1 worth a look/
Sleep 7s
