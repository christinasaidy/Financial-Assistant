"""Why a summary email was not sent. Each message is safe to show the user (the assistant reads it to them)."""


class EmailError(Exception):
    """Base class: the email was not sent."""


class NoEmailAddress(EmailError):
    def __init__(self) -> None:
        super().__init__("This account has no email address to send to")


class EmailLimitReached(EmailError):
    def __init__(self, limit: int) -> None:
        super().__init__(f"The user has already had {limit} summary emails today, the most a day; they can ask "
                         "again tomorrow")  # fmt: skip


class NothingToSend(EmailError):
    def __init__(self, month_name: str) -> None:
        super().__init__(f"There are no confirmed receipts in {month_name}, so there is nothing to summarise")


class FutureMonth(EmailError):
    def __init__(self) -> None:
        super().__init__("That month has not started yet; a summary can be emailed for this month or an earlier one")


class EmailNotSent(EmailError):
    """The email service refused or could not be reached. The detail is for the log, never the user."""

    def __init__(self, detail: str) -> None:
        super().__init__("The email could not be sent right now; try again later")
        self.detail = detail
