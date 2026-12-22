"""Carry postprocessor worker logs into the parent process's log.

A worker writes its log records to stderr as `LEVEL logger: message` lines
(`configure_worker_logging`). The parent drains that pipe on a daemon thread
(`StderrRelay`) and re-logs every line under the worker's logger name at the
worker's level. Draining matters as much as relaying: an unread pipe fills at
about 64 KB, and the worker then blocks on its next log write.
"""

from __future__ import annotations

import logging
import os
import re
import threading
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from typing import IO

LOG_LEVEL_ENV = "WORDLIFT_POSTPROCESSOR_LOG_LEVEL"
WORKER_LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"
TAIL_LINES = 200

relay_logger = logging.getLogger("wordlift_sdk.kg_build.postprocessors.worker")

_LINE_RE = re.compile(r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL) ([\w.\-]+): (.*)$")

_Log = Callable[[str, int, str], None]


def worker_environment(environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    """The worker's environment: the parent's, plus the parent's log level."""
    env = dict(environ)
    env.setdefault(
        LOG_LEVEL_ENV, logging.getLevelName(logging.getLogger().getEffectiveLevel())
    )
    return env


def configure_worker_logging(environ: Mapping[str, str] = os.environ) -> None:
    """Send the worker's log records to stderr in the format the relay parses."""
    level = environ.get(LOG_LEVEL_ENV, "").strip().upper() or "WARNING"
    if not isinstance(logging.getLevelName(level), int):
        level = "WARNING"
    logging.basicConfig(level=level, format=WORKER_LOG_FORMAT, force=True)


def _log(name: str, level: int, message: str) -> None:
    logging.getLogger(name).log(level, message)


def relay_lines(lines: Iterable[str], source: str, log: _Log = _log) -> None:
    """Re-log worker stderr lines.

    A line in the worker format keeps its logger and level. Any other line (a
    traceback, a `warnings` message, output from a worker that predates this
    format) goes to `relay_logger`, prefixed with the class path, at the level
    of the last parsed line: a traceback's lines stay at its record's level.
    """
    level = logging.WARNING
    for raw in lines:
        line = raw.rstrip("\r\n")
        if not line.strip():
            continue
        match = _LINE_RE.match(line)
        if match:
            level = logging.getLevelName(match.group(1))
            log(match.group(2), level, match.group(3))
        else:
            log(relay_logger.name, level, f"[{source}] {line}")


class StderrRelay:
    """Drain a worker's stderr on a daemon thread and keep its last lines."""

    def __init__(self, stream: IO[str], source: str, log: _Log = _log) -> None:
        self._stream = stream
        self._source = source
        self._log = log
        self._tail: deque[str] = deque(maxlen=TAIL_LINES)
        self._thread = threading.Thread(
            target=self._run, name=f"postprocessor-stderr:{source}", daemon=True
        )
        self._thread.start()

    def _lines(self) -> Iterable[str]:
        for line in self._stream:
            self._tail.append(line.rstrip("\r\n"))
            yield line

    def _run(self) -> None:
        try:
            relay_lines(self._lines(), self._source, self._log)
        except Exception as exc:
            if not self._stream.closed:  # a closed pipe is a normal end
                relay_logger.warning(
                    "Stopped relaying stderr for %s: %r", self._source, exc
                )

    def tail(self, timeout: float = 2.0) -> str:
        """The last lines, once the worker's stderr has closed or `timeout` passes."""
        self._thread.join(timeout)
        return "\n".join(list(self._tail)).strip()
