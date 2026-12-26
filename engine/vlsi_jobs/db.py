"""Opens a database: a SQLite file on one computer, or a hosted Postgres."""

from __future__ import annotations

import sqlalchemy as sa

LOCAL = {None, "", "localhost", "127.0.0.1"}


def connect(address: str) -> sa.Engine:
    """Errors never repeat the values in a query: they can be people's data, and logs may be public."""
    url = sa.make_url(address)
    if url.drivername not in ("postgres", "postgresql"):
        return sa.create_engine(url, hide_parameters=True)
    url = url.set(drivername="postgresql+psycopg")
    if url.host not in LOCAL and "sslmode" not in url.query:
        url = url.update_query_dict({"sslmode": "require"})
    return sa.create_engine(
        url,
        hide_parameters=True,
        # A free database sleeps when idle and drops its connections, so test each one before use.
        pool_pre_ping=True,
        pool_recycle=240,
        pool_size=2,  # per server; several may run at once
        max_overflow=3,
        connect_args={"prepare_threshold": None, "connect_timeout": 15},  # works through a connection pooler
    )


def storable(text: str) -> str:
    """Without the characters Postgres refuses: NUL and halves of a broken emoji."""
    return text.replace("\x00", "").encode("utf-8", "ignore").decode()
