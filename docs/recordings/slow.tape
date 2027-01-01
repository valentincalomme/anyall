# Shown in docs/guides/migrate.md

Output site/assets/recordings/slow.gif

Source docs/recordings/settings.tape
Set Height 840

# Put the example in a project of its own
Hide
Type `project=$(mktemp -d) && mkdir $project/src && cp docs/recordings/shop.py $project/src && cd $project && clear`
Enter
Wait
Show

Sleep 500ms
Type "python -m anyall find src --unclear"
Sleep 300ms
Enter
Wait+Screen /unclear: can't see inside in_stock/
Sleep 6s

Hide
Type "clear"
Enter
Wait
Show

Type "python -m anyall find src --slow in_stock"
Sleep 300ms
Enter
Wait+Screen /slow: in_stock, as you said/
Sleep 6s
