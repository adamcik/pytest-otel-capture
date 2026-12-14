"""SDK-version-sensitive imports and legacy global-provider reset support."""

from typing import TYPE_CHECKING, cast

import opentelemetry.metrics._internal
import opentelemetry.trace
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.util._once import Once

# Keep static types resolvable on the minimum SDK. In 1.46 the old modules
# re-export the public types; these imports never execute at runtime.
if TYPE_CHECKING:
    import opentelemetry._logs as logs_api
    from opentelemetry.sdk._logs import LoggerProvider, ReadableLogRecord
    from opentelemetry.sdk._logs.export import (
        InMemoryLogRecordExporter,
        SimpleLogRecordProcessor,
    )
else:
    # Only a missing namespace permits fallback: dependency failures inside an
    # available public module must propagate.
    try:
        import opentelemetry.logs as logs_api
    except ModuleNotFoundError as exc:
        if exc.name != "opentelemetry.logs":
            raise
        import opentelemetry._logs as logs_api

    try:
        from opentelemetry.sdk.logs import LoggerProvider, ReadableLogRecord
    except ModuleNotFoundError as exc:
        if exc.name != "opentelemetry.sdk.logs":
            raise
        from opentelemetry.sdk._logs import LoggerProvider, ReadableLogRecord

    try:
        from opentelemetry.sdk.logs.export import (
            InMemoryLogRecordExporter,
            SimpleLogRecordProcessor,
        )
    except ModuleNotFoundError as exc:
        if exc.name not in {"opentelemetry.sdk.logs", "opentelemetry.sdk.logs.export"}:
            raise
        from opentelemetry.sdk._logs.export import (
            InMemoryLogRecordExporter,
            SimpleLogRecordProcessor,
        )

__all__ = [
    "InMemoryLogRecordExporter",
    "InMemoryMetricReader",
    "InMemorySpanExporter",
    "LoggerProvider",
    "SimpleLogRecordProcessor",
    "logs_api",
    "reset_otel_once",
]


def reset_otel_once() -> None:
    """Permit replacing global trace/metric providers; not a provider teardown.

    Prefer tests that do not need to replace globals. When that is impractical,
    this private, test-only escape hatch may enable sequential replacement.
    It leaves current providers installed and excludes the logging guard.
    Callers own shutdown, instrumentor/handler removal, and finishing background
    work. Previously acquired tracers, meters, and loggers may remain bound to
    old providers; concurrent use in one process is unsupported.

    Compare upstream's broader test-only reset (provider, proxy, and guard):
    https://github.com/open-telemetry/opentelemetry-python/blob/v1.45.1/tests/opentelemetry-test-utils/src/opentelemetry/test/globals_test.py
    Their utilities disclaim external support; this helper intentionally only
    re-arms the trace/metric guards rather than clearing or restoring globals.
    """
    opentelemetry.trace._TRACER_PROVIDER_SET_ONCE = Once()  # pyright: ignore[reportPrivateUsage]
    opentelemetry.metrics._internal._METER_PROVIDER_SET_ONCE = Once()  # pyright: ignore[reportPrivateUsage]


def drain_spans(exporter: InMemorySpanExporter) -> tuple[ReadableSpan, ...]:
    # SDK getters and clear() lock independently. Use the export lock once so
    # an emission cannot be deleted without belonging to the returned batch.
    with exporter._lock:  # pyright: ignore[reportPrivateUsage]
        spans = tuple(exporter._finished_spans)  # pyright: ignore[reportPrivateUsage]
        exporter._finished_spans.clear()  # pyright: ignore[reportPrivateUsage]
    return spans


def drain_logs(exporter: InMemoryLogRecordExporter) -> tuple[ReadableLogRecord, ...]:
    with exporter._lock:  # pyright: ignore[reportPrivateUsage]
        records = cast(list[ReadableLogRecord], exporter._logs)  # pyright: ignore[reportPrivateUsage, reportUnknownMemberType]
        logs = tuple(records)
        records.clear()
    return logs
