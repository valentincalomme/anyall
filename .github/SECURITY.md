# Security

## Report a vulnerability

Please don't open an issue for it, because everyone can read those. [Report it privately](https://github.com/valentincalomme/anyall/security/advisories/new) instead. You need a GitHub account, and only you and the maintainers can see what you send.

Describe what someone could do with it, and how to repeat it: the code or the command, and the version of anyall. Leave out code that isn't yours to share.

We answer in the private report, and work out a fix with you there. Once a version with the fix is on PyPI, we publish what was wrong, and name you if you want that.

## Which versions get fixes

Only the newest one on PyPI, which can be a trial version such as `0.1.0rc1`. Fixes come in a new version.

## What counts

`python -m anyall find` reads code that other people may have written, so that code should not be able to do harm. For example, this is a vulnerability:

- a Python file that runs code, or changes files, when `find` only reads it

These are not:

- anyall runs the checks that you give it, on the inputs that you give it. Only use checks that you trust.
- A result can hold the text of an error from a check, or the value of a property of an input. Look at what is in it before you share or store it.
- anyall changes the answer of `all` or `any`. That is a [bug](https://github.com/valentincalomme/anyall/issues), unless it puts someone at risk.
