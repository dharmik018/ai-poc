class AppError(Exception):
    """An expected problem, with a message that is safe to show."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


class LoginNeeded(Exception):
    """A visitor opened a page that needs a login."""
