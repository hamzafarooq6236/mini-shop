import os
from pathlib import Path

import pytest
import pytest_html
from selenium import webdriver

BASE_URL = os.environ.get("BASE_URL", "http://frontend:8000")
SELENIUM_URL = os.environ.get("SELENIUM_URL", "http://selenium:4444")
SCREENSHOTS = Path("reports/functional/screenshots")


@pytest.fixture(scope="session")
def browser():
    options = webdriver.ChromeOptions()
    options.add_argument("--window-size=1200,1000")
    driver = webdriver.Remote(command_executor=SELENIUM_URL, options=options)
    yield driver
    driver.quit()


@pytest.fixture
def shop(browser):
    browser.get(BASE_URL)
    return browser


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Save a screenshot of every failed test and attach it to the HTML report."""
    report = (yield).get_result()
    driver = item.funcargs.get("browser")
    if report.failed and driver:
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(str(SCREENSHOTS / f"{item.name}-{report.when}.png"))
        image = pytest_html.extras.png(driver.get_screenshot_as_base64())
        report.extras = [*getattr(report, "extras", []), image]


def pytest_html_report_title(report):
    report.title = "Mini Shop functional tests"


def pytest_html_results_summary(prefix, summary, postfix):
    # Jenkins shows reports in a sandbox without browser storage, which the report's script needs.
    prefix.append(
        "<script>try { sessionStorage } catch { Object.defineProperty(window, 'sessionStorage', "
        "{ value: { getItem: () => null, setItem() {} } }) }</script>"
    )
