"""Shared field validators for retrieval-engine request schemas."""


def normalize_optional_lowercase(value: str | None) -> str | None:
    """Lowercase and strip a non-empty optional string, preserving falsy values."""
    if value:
        return value.lower().strip()
    return value
