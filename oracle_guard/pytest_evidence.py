"""Record actual Python exception identity during pytest call reporting."""
import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    if call.when == "call" and call.excinfo is not None:
        exc = call.excinfo.value
        if isinstance(exc, AssertionError):
            kind = "AssertionError"
        elif isinstance(exc, pytest.fail.Exception):
            kind = "Failed"
        else:
            kind = type(exc).__module__ + "." + type(exc).__qualname__
        item.user_properties.append(("og_call_type", kind))
    yield
