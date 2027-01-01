"""Checks that change their own order."""


def test_self_tuning() -> None:
    """It starts with the order as written, and changes it when it knows enough."""
    known, blocked = {"ada@example.com"}, {"spam"}

    def email_is_new(account: dict[str, str]) -> bool:
        return account["email"] not in known

    def bio_is_clean(account: dict[str, str]) -> bool:
        return not blocked & set(account["bio"].split())

    # --8<-- [start:define]
    from anyall import checks, tune

    account_checks = tune(all, checks(bio_is_clean, email_is_new))

    def accept(account: dict[str, str]) -> bool:
        return all(account_checks(account))

    # --8<-- [end:define]
    assert accept({"email": "grace@example.com", "bio": "I write compilers"})
    assert not accept({"email": "ada@example.com", "bio": "I write programs"})

    # --8<-- [start:control]
    account_checks = tune(
        all,
        checks(bio_is_clean, email_is_new),
        explore=0.01,  # add at most about 1% to the usual time
        window=500,  # remember the last 500 explored inputs
        ttl=3600,  # and forget them after an hour
    )

    print(account_checks.info())  # the order in use, and the statistics behind it
    account_checks.reset()  # forget everything and go back to the written order
    # --8<-- [end:control]
    assert account_checks.info().inputs == 0
