import subprocess
import sys
from importlib.util import find_spec

import pytest


def test_imports_with_deprecations_as_errors() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::DeprecationWarning",
            "-c",
            "import pytest_otel_capture._compat",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(
    find_spec("opentelemetry.sdk.logs") is None,
    reason="public logging namespaces require OpenTelemetry 1.46",
)
@pytest.mark.parametrize(
    "module",
    ["opentelemetry.logs", "opentelemetry.sdk.logs", "opentelemetry.sdk.logs.export"],
)
@pytest.mark.parametrize("error", ["ImportError", "ModuleNotFoundError"])
def test_public_logging_import_failures_are_not_hidden(module: str, error: str) -> None:
    # Fault injection distinguishes an unavailable namespace from a broken
    # dependency inside it; real old/new SDKs cover successful imports in CI.
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::DeprecationWarning",
            "-c",
            f"""
import sys
from importlib.abc import MetaPathFinder

class BrokenDependency(MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == {module!r}:
            raise {error}("broken logging dependency", name="missing_dependency")

sys.meta_path.insert(0, BrokenDependency())
try:
    import pytest_otel_capture
except {error} as exc:
    assert exc.name == "missing_dependency"
else:
    raise AssertionError("dependency failure was hidden by a fallback")
""",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
