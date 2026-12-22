from __future__ import annotations

import io
import logging
import sys
import textwrap
import time
from pathlib import Path

import pytest
from rdflib import Graph

from tests.kg_build.postprocessors.test_postprocessors import (
    _sample_context,
    _sample_graph,
)
from wordlift_sdk.kg_build.postprocessors.subprocess import (
    OneshotSubprocessPostprocessor,
    PersistentPostprocessorClient,
    PersistentSubprocessPostprocessor,
)
from wordlift_sdk.kg_build.postprocessors.graph_io import _write_graph_nquads
from wordlift_sdk.kg_build.postprocessors.types import (
    PersistentWorkerTransportError,
    PostprocessorSpec,
)
from wordlift_sdk.kg_build.postprocessors.worker_logs import (
    LOG_LEVEL_ENV,
    TAIL_LINES,
    StderrRelay,
    configure_worker_logging,
    relay_lines,
    relay_logger,
    worker_environment,
)


def _collector() -> tuple[list[tuple[str, int, str]], object]:
    seen: list[tuple[str, int, str]] = []
    return seen, lambda name, level, message: seen.append((name, level, message))


def _spec(class_path: str, timeout: int = 20) -> PostprocessorSpec:
    return PostprocessorSpec(
        class_path=class_path,
        python=sys.executable,
        timeout_seconds=timeout,
        enabled=True,
        keep_temp_on_error=False,
    )


def _write_module(root: Path, body: str) -> None:
    (root / "noisy_pp.py").write_text(textwrap.dedent(body), encoding="utf-8")


def test_relay_keeps_logger_and_level_of_formatted_lines() -> None:
    seen, log = _collector()
    relay_lines(
        [
            "INFO acme.pages: no release on /a\n",
            "ERROR acme.pages: boom\n",
            "Traceback (most recent call last):\n",
            "\n",
        ],
        "acme:Pp",
        log,
    )
    assert seen == [
        ("acme.pages", logging.INFO, "no release on /a"),
        ("acme.pages", logging.ERROR, "boom"),
        (
            relay_logger.name,
            logging.ERROR,
            "[acme:Pp] Traceback (most recent call last):",
        ),
    ]


def test_relay_logs_unformatted_lines_as_warnings() -> None:
    """Output from a worker on an older SDK, or from `warnings`, still surfaces."""
    seen, log = _collector()
    relay_lines(["a bare lastResort message"], "acme:Pp", log)
    assert seen == [
        (relay_logger.name, logging.WARNING, "[acme:Pp] a bare lastResort message")
    ]


def test_relay_reaches_the_parent_logging_tree(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        relay_lines(["WARNING acme.pages: soft 404 on /b"], "acme:Pp")
    assert [(r.name, r.levelno, r.getMessage()) for r in caplog.records] == [
        ("acme.pages", logging.WARNING, "soft 404 on /b")
    ]


def test_stderr_relay_drains_the_stream_and_keeps_a_bounded_tail() -> None:
    seen, log = _collector()
    lines = "".join(f"WARNING acme: line {i}\n" for i in range(TAIL_LINES + 10))
    relay = StderrRelay(io.StringIO(lines), "acme:Pp", log)
    tail = relay.tail()
    assert len(seen) == TAIL_LINES + 10
    assert tail.splitlines()[0] == "WARNING acme: line 10"
    assert len(tail.splitlines()) == TAIL_LINES


def test_stderr_relay_survives_a_closed_stream() -> None:
    stream = io.StringIO("WARNING acme: x\n")
    stream.close()
    assert StderrRelay(stream, "acme:Pp").tail() == ""


def test_worker_environment_passes_the_parent_level_without_overriding() -> None:
    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.INFO)
    try:
        assert worker_environment({"A": "1"}) == {"A": "1", LOG_LEVEL_ENV: "INFO"}
        assert worker_environment({LOG_LEVEL_ENV: "DEBUG"})[LOG_LEVEL_ENV] == "DEBUG"
    finally:
        root.setLevel(previous)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("info", logging.INFO), ("", logging.WARNING), ("LOUD", logging.WARNING)],
)
def test_configure_worker_logging_reads_the_level(value: str, expected: int) -> None:
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    try:
        configure_worker_logging({LOG_LEVEL_ENV: value})
        assert root.level == expected
        assert root.handlers[0].formatter._fmt == "%(levelname)s %(name)s: %(message)s"
    finally:
        root.handlers[:] = handlers
        root.setLevel(level)


def test_a_noisy_persistent_worker_neither_loses_logs_nor_blocks(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Before the relay, ~64 KB of warnings filled the unread stderr pipe: the
    worker blocked on its next write and the job raised TimeoutExpired."""
    lines_per_job = 400
    _write_module(
        tmp_path,
        f"""
        import logging
        log = logging.getLogger("acme.noisy")
        class Noisy:
            def process_graph(self, graph, context):
                log.info("info is below the parent level")
                for i in range({lines_per_job}):
                    log.warning("line %05d %s", i, "x" * 90)
                return graph
        """,
    )
    _write_graph_nquads(Graph(), tmp_path / "in.nq")
    client = PersistentPostprocessorClient(
        spec=_spec("noisy_pp:Noisy"), root_dir=tmp_path
    )
    with caplog.at_level(logging.WARNING):
        started = time.monotonic()
        for _ in range(3):
            client.process_graph(
                input_graph_path=tmp_path / "in.nq",
                output_graph_path=tmp_path / "out.nq",
                context_payload={},
            )
        client.close()
    assert time.monotonic() - started < 15
    relayed = [r for r in caplog.records if r.name == "acme.noisy"]
    assert len(relayed) == 3 * lines_per_job
    assert all(r.levelno == logging.WARNING for r in relayed)


def test_a_worker_that_dies_reports_its_stderr_tail(tmp_path: Path) -> None:
    _write_module(
        tmp_path,
        """
        import logging, os
        class Dies:
            def process_graph(self, graph, context):
                logging.getLogger("acme.dies").error("about to exit")
                os._exit(3)
        """,
    )
    _write_graph_nquads(Graph(), tmp_path / "in.nq")
    client = PersistentPostprocessorClient(
        spec=_spec("noisy_pp:Dies"), root_dir=tmp_path
    )
    with pytest.raises(
        PersistentWorkerTransportError, match="ERROR acme.dies: about to exit"
    ):
        client.process_graph(
            input_graph_path=tmp_path / "in.nq",
            output_graph_path=tmp_path / "out.nq",
            context_payload={},
        )


def test_close_waits_for_the_worker_so_its_last_lines_are_relayed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write_module(
        tmp_path,
        """
        import atexit, logging
        atexit.register(lambda: logging.getLogger("acme.bye").warning("shutting down"))
        class Quiet:
            def process_graph(self, graph, context):
                return graph
        """,
    )
    processor = PersistentSubprocessPostprocessor(
        spec=_spec("noisy_pp:Quiet"), root_dir=tmp_path
    )
    _write_graph_nquads(Graph(), tmp_path / "in.nq")
    with caplog.at_level(logging.WARNING):
        processor.process_graph(_sample_graph(), _sample_context())
        processor.close()
    assert ("acme.bye", "shutting down") in [
        (r.name, r.getMessage()) for r in caplog.records
    ]


def test_oneshot_worker_logs_are_relayed_on_success(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write_module(
        tmp_path,
        """
        import logging
        class Once:
            def process_graph(self, graph, context):
                logging.getLogger("acme.once").warning("ran once")
                return graph
        """,
    )
    processor = OneshotSubprocessPostprocessor(
        spec=_spec("noisy_pp:Once"), root_dir=tmp_path
    )
    with caplog.at_level(logging.WARNING):
        processor.process_graph(_sample_graph(), _sample_context())
    assert ("acme.once", "ran once") in [
        (r.name, r.getMessage()) for r in caplog.records
    ]


def test_stderr_relay_logs_why_it_stopped_on_an_unexpected_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Broken(io.StringIO):
        def __iter__(self):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    with caplog.at_level(logging.WARNING):
        StderrRelay(Broken(), "acme:Pp").tail()
    assert any(
        r.name == relay_logger.name
        and "Stopped relaying stderr for acme:Pp" in r.getMessage()
        for r in caplog.records
    )


def test_a_stray_byte_on_stderr_neither_stops_the_relay_nor_blocks(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write_module(
        tmp_path,
        """
        import logging, os, sys
        log = logging.getLogger("acme.bytes")
        class Bytes:
            def process_graph(self, graph, context):
                sys.stderr.flush()
                os.write(2, b"\\xff\\xfe native noise\\n")
                for i in range(800):
                    log.warning("line %05d %s", i, "x" * 90)
                return graph
        """,
    )
    _write_graph_nquads(Graph(), tmp_path / "in.nq")
    client = PersistentPostprocessorClient(
        spec=_spec("noisy_pp:Bytes"), root_dir=tmp_path
    )
    with caplog.at_level(logging.WARNING):
        client.process_graph(
            input_graph_path=tmp_path / "in.nq",
            output_graph_path=tmp_path / "out.nq",
            context_payload={},
        )
        client.close()
    messages = [r.getMessage() for r in caplog.records]
    assert sum(r.name == "acme.bytes" for r in caplog.records) == 800
    assert any("native noise" in m for m in messages)
