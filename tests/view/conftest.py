"""Browser and page fixtures for the view's browser tests.

Checks the page's elements, not what's drawn, which differs from one
renderer to the next; but for where the panel's camera picture shows a
tag, black on white in any renderer. Drives Playwright itself, rather than
through pytest-playwright, whose browser fixture can't skip.

CI draws in software, several times slower than the sandbox: a test
waits for what the page shows, never for a set time.

Needs a Chromium that Playwright can start: its own, once
`uv run playwright install chromium` has downloaded it, or
`CHROMIUM_VARIABLE`'s. Where none starts the tests skip, unless
`REQUIRED_VARIABLE` is set.
"""

import os

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from ugot_simulator import mecanum, view_server
from ugot_simulator.arena_file import default_arena, default_arena_json

from .helpers import (
    _KEEP_SENT,
    _MISSING_FIELDS_LOGGED,
    _NO_ANTIALIASING,
    _TWO_FRAMES,
    PAGE_SIZE,
    TIMEOUT_S,
)

# Environment variables. Set to anything, a browser that can't start
# fails the tests rather than skipping them, as in CI, where a skip
# would pass unseen.
REQUIRED_VARIABLE = "VIEW_TEST_REQUIRED"


# A Chromium's executable, to start instead of Playwright's own.
CHROMIUM_VARIABLE = "VIEW_TEST_CHROMIUM"


# More arguments for the browser, separated by spaces.
CHROMIUM_ARGS_VARIABLE = "VIEW_TEST_CHROMIUM_ARGS"

# Minimal page with `index.html`'s importmap alone, for tests that run
# the view's ES modules directly without opening the 3D view.
_JS_HARNESS_HTML = """<!doctype html>
<script type="importmap">
{
  "imports": {
    "three": "./three/three.module.js",
    "three/addons/": "./three/addons/"
  }
}
</script>
"""


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get(CHROMIUM_VARIABLE) or None,
                args=os.environ.get(CHROMIUM_ARGS_VARIABLE, "").split(),
            )
        except PlaywrightError as error:
            if os.environ.get(REQUIRED_VARIABLE):
                raise
            # The rest of the message is a box around how to install,
            # which this says first, in one line.
            pytest.skip(
                "no browser (for Playwright's own: "
                "uv run playwright install chromium): "
                f"{error.message.splitlines()[0]}"
            )
        expect.set_options(timeout=TIMEOUT_S * 1000)
        yield browser
        browser.close()


@pytest.fixture
def open_page(browser: Browser, served):
    """Returns a function that opens the view's page on `served`'s server
    with any extra `init_scripts` or `routes` installed before navigation,
    avoiding a second 3D load via `page.reload()`. After the test, fails
    it on console errors, uncaught exceptions, or arena fields read that
    aren't sent (`_MISSING_FIELDS_LOGGED`).
    """
    server, *_ = served
    opened: list[tuple[Page, list[str]]] = []

    def open_(
        *,
        init_scripts: tuple[str, ...] = (),
        routes: tuple[tuple[str, object], ...] = (),
        before_goto=None,
        ignore_console_errors: bool = False,
    ) -> Page:
        page = browser.new_page(viewport=PAGE_SIZE)
        page.add_init_script(_NO_ANTIALIASING)
        page.add_init_script(_MISSING_FIELDS_LOGGED)
        page.add_init_script(_KEEP_SENT)
        for script in init_scripts:
            page.add_init_script(script)
        for pattern, handler in routes:
            page.route(pattern, handler)
        errors: list[str] = []
        if not ignore_console_errors:
            page.on(
                "console",
                lambda message: message.type == "error" and errors.append(message.text),
            )
        page.on("pageerror", lambda error: errors.append(f"uncaught: {error.stack}"))
        if before_goto is not None:
            before_goto(page)
        page.goto(f"http://127.0.0.1:{server.port}/")
        opened.append((page, errors))
        return page

    yield open_
    all_errors: list[str] = []
    try:
        for p, errors in opened:
            try:
                p.evaluate(_TWO_FRAMES)
            finally:
                p.close()
            all_errors.extend(errors)
    finally:
        for p, _ in opened:
            if not p.is_closed():
                p.close()
    assert not all_errors, "\n".join(all_errors)


@pytest.fixture
def page(open_page):
    """Returns the view's page, opened on `served`'s server."""
    return open_page()


@pytest.fixture(scope="session")
def _js_harness(browser: Browser, tmp_path_factory):
    """A shared view server and blank importmap page for tests that import
    and run the view's ES modules without opening the live view.
    """
    simulation = mecanum.simulation(default_arena())
    server = view_server.ViewServer(
        "127.0.0.1",
        0,
        simulation,
        view_server.WarningLog(),
        default_arena_json(),
        None,
        tmp_path_factory.mktemp("js-harness"),
    )
    old_check = view_server._CLOSE_CHECK_S
    view_server._CLOSE_CHECK_S = 0.005
    server.start()
    page = browser.new_page(viewport=PAGE_SIZE)
    page.add_init_script(_NO_ANTIALIASING)
    errors: list[str] = []
    page.on(
        "console",
        lambda message: message.type == "error" and errors.append(message.text),
    )
    page.on("pageerror", lambda error: errors.append(f"uncaught: {error.stack}"))
    page.route(
        "**/_js_test.html",
        lambda route: route.fulfill(
            status=200, content_type="text/html", body=_JS_HARNESS_HTML
        ),
    )
    page.goto(f"http://127.0.0.1:{server.port}/_js_test.html")
    try:
        yield page, errors
    finally:
        page.close()
        server.close()
        view_server._CLOSE_CHECK_S = old_check


@pytest.fixture
def js_page(_js_harness):
    """Returns the shared blank importmap page with per-test error checks
    and clean `localStorage` and reduced-motion state.
    """
    page, errors = _js_harness
    errors.clear()
    page.evaluate("() => localStorage.clear()")
    yield page
    page.emulate_media(reduced_motion="no-preference")
    assert not errors, "\n".join(errors)
