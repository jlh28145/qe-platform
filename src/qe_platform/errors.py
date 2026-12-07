"""Application errors without HTTP or persistence dependencies."""


class DomainError(Exception):
    def __init__(
        self, status: int, code: str, message: str, details: str | dict[str, int] = ""
    ) -> None:
        self.status, self.code, self.message, self.details = status, code, message, details
        super().__init__(message)
