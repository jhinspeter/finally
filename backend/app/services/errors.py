"""Errors raised by the services. Their messages are safe to show to the user."""


class TradingError(Exception):
    """A trade broke a business rule. The API returns it as a 400."""


class NotFoundError(Exception):
    """The requested item does not exist. The API returns it as a 404."""
