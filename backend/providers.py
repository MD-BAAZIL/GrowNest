"""Outbound adapter contract. Default mode never contacts an external service."""


class DeliveryUncertain(Exception):
    """A provider might have accepted this delivery."""


class Rejected(Exception):
    """A provider explicitly rejected this delivery."""


class Retryable(Rejected):
    """Provider explicitly refused this attempt due to a temporary rate limit."""
