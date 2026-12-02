"""Compose a suitable full display name without inventing first/last splits."""

from __future__ import annotations

# SQL expression for JOINs: prefer first+last when either is set, else username.
USER_DISPLAY_NAME_SQL = """
CASE
    WHEN NULLIF(TRIM(CONCAT_WS(' ', {alias}.first_name, {alias}.last_name)), '') IS NOT NULL
    THEN TRIM(CONCAT_WS(' ', {alias}.first_name, {alias}.last_name))
    ELSE {alias}.name
END
""".replace("\n", " ").strip()


def format_display_name(
    name: str, first_name: str | None = None, last_name: str | None = None
) -> str:
    parts = [part for part in (first_name, last_name) if part]
    return " ".join(parts) if parts else name


def user_display_name_sql(alias: str = "u") -> str:
    return USER_DISPLAY_NAME_SQL.format(alias=alias)
