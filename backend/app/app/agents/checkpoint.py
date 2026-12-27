from contextlib import contextmanager
from collections.abc import Iterator
from langgraph.checkpoint.postgres import PostgresSaver
from ..core.config import get_settings

@contextmanager
def postgres_checkpointer() -> Iterator[PostgresSaver]:
    """Open a durable PostgreSQL checkpoint store for a graph lifecycle."""
    settings = get_settings()
    with PostgresSaver.from_conn_string(settings.database_url) as saver:
        saver.setup()
        yield saver
