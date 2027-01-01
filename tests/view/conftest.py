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
from playwright.sync_api import Browser, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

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
def page(browser: Browser, served):
    """Returns the view's page, opened on `served`'s server. After the
    test, fails it if the page logged an error to the console or threw
    an exception nothing caught, up to its next two frames, or read a
    field the `arena` event hasn't (`_MISSING_FIELDS_LOGGED`).
    """
    server, *_ = served
    page = browser.new_page(viewport=PAGE_SIZE)
    page.add_init_script(_NO_ANTIALIASING)
    page.add_init_script(_MISSING_FIELDS_LOGGED)
    page.add_init_script(_KEEP_SENT)
    errors: list[str] = []
    page.on(
        "console",
        lambda message: message.type == "error" and errors.append(message.text),
    )
    page.on("pageerror", lambda error: errors.append(f"uncaught: {error.stack}"))
    page.goto(f"http://127.0.0.1:{server.port}/")
    yield page
    page.evaluate(_TWO_FRAMES)
    page.close()
    assert not errors, "\n".join(errors)
