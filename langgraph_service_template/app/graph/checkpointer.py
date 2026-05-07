import atexit
import logging
from contextlib import ExitStack
from functools import lru_cache

from langgraph.checkpoint.memory import MemorySaver

from ..settings import get_settings


_EXIT_STACK = ExitStack()
_LOGGER = logging.getLogger(__name__)
atexit.register(_EXIT_STACK.close)


@lru_cache(maxsize=1)
def get_checkpointer():
    settings = get_settings()
    if settings.langgraph_checkpointer.lower() == "postgres":
        try:
            from langgraph.checkpoint.postgres import PostgresSaver

            saver = _EXIT_STACK.enter_context(
                PostgresSaver.from_conn_string(settings.postgres_checkpointer_dsn)
            )
            if settings.langgraph_checkpointer_auto_setup:
                saver.setup()
            return saver
        except Exception as exc:
            _LOGGER.warning("Falling back to in-memory checkpointer: %s", exc)
            return MemorySaver()
    return MemorySaver()
