"""Canonicalize supported gender spellings only; unknown values keep their meaning."""
SUPPORTED_GENDERS = frozenset(("male", "female", "other"))


def normalize_gender(value):
    if isinstance(value, str):
        candidate = value.strip().lower()
        if candidate in SUPPORTED_GENDERS:
            return candidate
    return value
