"""
RobotIR Backend Registry — Version 2.

Extends v1 with:
- BackendFactory: creates backends by name, with optional config
- BackendDiscovery: scans for backends in a package
- Metadata queries: find backends by robot_id, language, vendor
"""

from __future__ import annotations

from typing import Any, Callable

from robotir.backend.base import Backend, BackendMetadata


# ---------------------------------------------------------------------------
# Backend Registry (singleton)
# ---------------------------------------------------------------------------


class BackendRegistry:
    """
    Singleton registry mapping backend names to Backend instances.

    Backends self-register at import time via ``register_or_replace()``.
    The compiler core and CLI resolve backends through this registry,
    maintaining full Dependency Inversion.
    """

    _instance: "BackendRegistry | None" = None
    _backends: dict[str, Backend]

    def __new__(cls) -> "BackendRegistry":
        if cls._instance is None:
            instance = super().__new__(cls)
            instance._backends = {}
            cls._instance = instance
        return cls._instance

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    @classmethod
    def register(cls, backend: Backend) -> None:
        """Register a backend. Raises ValueError if name already taken."""
        registry = cls()
        if backend.name in registry._backends:
            raise ValueError(
                f"Backend '{backend.name}' is already registered. "
                f"Use register_or_replace() to override."
            )
        registry._backends[backend.name] = backend

    @classmethod
    def register_or_replace(cls, backend: Backend) -> None:
        """Register a backend, replacing any existing registration."""
        cls()._backends[backend.name] = backend

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    @classmethod
    def get(cls, name: str) -> Backend | None:
        """Return the backend registered under *name*, or None."""
        return cls()._backends.get(name)

    @classmethod
    def all_backends(cls) -> list[Backend]:
        """Return all registered backends."""
        return list(cls()._backends.values())

    @classmethod
    def names(cls) -> list[str]:
        """Return all registered backend names."""
        return list(cls()._backends.keys())

    @classmethod
    def reset(cls) -> None:
        """Clear all registrations (useful in tests)."""
        cls()._backends.clear()

    # ------------------------------------------------------------------
    # Metadata queries (Version 2)
    # ------------------------------------------------------------------

    @classmethod
    def find_for_robot(cls, robot_id: str) -> list[Backend]:
        """Return all backends that declare support for *robot_id*."""
        return [
            b for b in cls.all_backends()
            if robot_id in b.supported_robots
        ]

    @classmethod
    def find_by_vendor(cls, vendor: str) -> list[Backend]:
        """Return all backends whose metadata.vendor matches (case-insensitive)."""
        vendor_lower = vendor.lower()
        result: list[Backend] = []
        for b in cls.all_backends():
            try:
                if vendor_lower in b.metadata.vendor.lower():
                    result.append(b)
            except Exception:
                pass
        return result

    @classmethod
    def find_by_language(cls, language: str) -> list[Backend]:
        """Return all backends whose metadata.language matches (case-insensitive)."""
        lang_lower = language.lower()
        result: list[Backend] = []
        for b in cls.all_backends():
            try:
                if lang_lower in b.metadata.language.lower():
                    result.append(b)
            except Exception:
                pass
        return result

    @classmethod
    def all_metadata(cls) -> list[BackendMetadata]:
        """Return metadata descriptors for all registered backends."""
        result: list[BackendMetadata] = []
        for b in cls.all_backends():
            try:
                result.append(b.metadata)
            except Exception:
                pass
        return result


# ---------------------------------------------------------------------------
# Backend Factory (Version 2)
# ---------------------------------------------------------------------------


class BackendFactory:
    """
    Creates Backend instances by name, with optional per-instance configuration.

    Separates object construction from the registry, following the
    Factory pattern and keeping backends stateless singletons in the registry
    while allowing parameterised creation for advanced use cases.

    Usage::

        factory = BackendFactory()
        backend = factory.create("rapid", options={"module_name": "MyModule"})
    """

    _creators: dict[str, Callable[..., Backend]] = {}

    @classmethod
    def register_creator(cls, name: str, creator: Callable[..., Backend]) -> None:
        """
        Register a factory function for backend *name*.

        The creator is called with keyword arguments from ``options``.
        If no creator is registered for a name, the registry singleton
        is used as a fallback.
        """
        cls._creators[name] = creator

    @classmethod
    def create(cls, name: str, options: dict[str, Any] | None = None) -> Backend | None:
        """
        Create (or return) a backend by name.

        If a creator is registered, it is called with ``options``.
        Otherwise the singleton from BackendRegistry is returned.

        Returns None if the backend is not found.
        """
        opts = options or {}
        if name in cls._creators:
            return cls._creators[name](**opts)
        return BackendRegistry.get(name)

    @classmethod
    def available(cls) -> list[str]:
        """Return names of all available backends (registry + factory creators)."""
        names = set(BackendRegistry.names()) | set(cls._creators.keys())
        return sorted(names)
