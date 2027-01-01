"""The first page that people follow."""


def test_getting_started() -> None:
    """It goes from a few checks to what failed, and to what they cost."""
    # --8<-- [start:define]
    from anyall import checks

    def has_name(user: dict[str, str]) -> bool:
        return user["name"] != ""

    def has_email(user: dict[str, str]) -> bool:
        return "@" in user["email"]

    def is_new(user: dict[str, str]) -> bool:
        return user["email"] not in {"ada@example.com", "bob@example.com"}

    valid = checks(has_name, has_email, is_new)
    # --8<-- [end:define]

    # --8<-- [start:use]
    user = {"name": "", "email": "ada@example.com"}

    if all(valid(user)):
        print("welcome")
    # --8<-- [end:use]

    # --8<-- [start:explain]
    print(valid(user).explain())
    # --8<-- [end:explain]
    assert (
        str(valid(user).explain())
        == """\
failed   has_name
passed   has_email
failed   is_new"""
    )

    # --8<-- [start:profile]
    from anyall import profile

    users = [{"name": "Ada", "email": f"{n}@example.com" if n % 3 else ""} for n in range(90)]
    print(profile(all, valid, users))
    # --8<-- [end:profile]
    assert profile(all, valid, users).stats[1].decided == 30
