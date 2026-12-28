"""Problems we can explain in plain words. The command line prints them without a traceback."""


class BaithakError(Exception):
    """Base class for every expected problem."""


class ConfigError(BaithakError):
    """A settings file is missing or wrong."""


class MissingKey(BaithakError):
    """The API key is not in the project's .env file."""


class PricesOutOfDate(BaithakError):
    """The price file has expired, so no cost can be trusted."""


class BudgetExceeded(BaithakError):
    """The next call could take the run past its spending cap."""


class VagueCard(BaithakError):
    """The idea card leaves out something we need, so the founder has to say more."""


class PlaceUnknown(BaithakError):
    """The people dataset does not know the card's city or state."""


class PeopleMissing(BaithakError):
    """The simulated people are not on disk, or too few of them fit."""


class NotThere(BaithakError):
    """The web app was asked for an idea or notes that do not exist, or no longer do."""


class Busy(BaithakError):
    """The web app does one piece of paid work at a time, and one is still going on."""


class ProviderError(BaithakError):
    """The model service refused a call, failed, or could not be reached."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        code: str | None = None,
        retryable: bool = False,
        retry_after: float | None = None,
        maybe_billed: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after
        self.maybe_billed = maybe_billed
