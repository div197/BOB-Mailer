"""Provider-neutral contracts and runtime provider resolution for v3.

The application domain speaks in terms of an email provider contract. The
ZeptoMail adapter remains the default implementation, while the registry lets
tests, self-hosted transports, or future provider adapters be introduced
without changing queue, campaign, or API code.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from .config import settings


@runtime_checkable
class EmailProvider(Protocol):
    """Minimum provider surface required by the worker and API."""

    def send(self, **kwargs: Any) -> dict[str, Any]:
        """Submit one email and return a normalized result dictionary."""

    def send_batch(self, emails: list[dict[str, Any]], **kwargs: Any) -> list[dict[str, Any]]:
        """Submit a batch and return one normalized result per item."""

    def test_connection(self) -> dict[str, Any]:
        """Return configuration/endpoint readiness without sending an email."""


class ProviderRegistry:
    """Small explicit registry for provider factories."""

    def __init__(self):
        self._factories: dict[str, Callable[..., EmailProvider]] = {}

    def register(self, name: str, factory: Callable[..., EmailProvider]) -> None:
        normalized = name.strip().lower()
        if not normalized or not normalized.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Provider name must contain only letters, numbers, '-' or '_'")
        self._factories[normalized] = factory

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._factories))

    def create(self, name: str, **kwargs: Any) -> EmailProvider:
        normalized = name.strip().lower()
        factory = self._factories.get(normalized)
        if factory is None:
            available = ", ".join(self.names()) or "none"
            raise ValueError(f"Unknown email provider '{name}'. Available providers: {available}")
        return factory(**kwargs)


provider_registry = ProviderRegistry()


def _zeptomail_factory(**kwargs: Any) -> EmailProvider:
    from .sender import ZeptoMailer

    return ZeptoMailer(**kwargs)


def _smtp_factory(**kwargs: Any) -> EmailProvider:
    from .providers_smtp import SMTPMailer

    return SMTPMailer(**kwargs)


provider_registry.register("zeptomail", _zeptomail_factory)
provider_registry.register("smtp", _smtp_factory)


def get_provider(name: str | None = None, **kwargs: Any) -> EmailProvider:
    """Resolve the configured provider or an explicit provider name."""

    return provider_registry.create(name or settings.email_provider, **kwargs)


__all__ = ["EmailProvider", "ProviderRegistry", "provider_registry", "get_provider"]
