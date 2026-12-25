"""User workflows in a real browser. Each one crosses all services and the database."""
import uuid

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait


def submit_and_wait(driver, button):
    """Click, then wait for the page that the redirect loads."""
    old_page = driver.find_element(By.TAG_NAME, "html")
    button.click()
    WebDriverWait(driver, 15).until(ec.staleness_of(old_page))
    return WebDriverWait(driver, 15).until(
        ec.visibility_of_element_located((By.CSS_SELECTOR, "[role=status]"))
    ).text


def product_row(driver, name):
    return driver.find_element(By.CSS_SELECTOR, f'#products tr[data-name="{name}"]')


def stock(driver, name):
    return int(product_row(driver, name).find_element(By.CLASS_NAME, "stock").text)


def order(driver, name, quantity):
    row = product_row(driver, name)
    field = row.find_element(By.NAME, "quantity")
    field.clear()
    field.send_keys(str(quantity))
    return submit_and_wait(driver, row.find_element(By.TAG_NAME, "button"))


@pytest.fixture
def product(shop):
    """Add a fresh product (10 in stock, $12.50) through the UI."""
    name = f"Test {uuid.uuid4().hex[:8]}"
    form = shop.find_element(By.ID, "add-product")
    for field, value in (("name", name), ("price", "12.50"), ("stock", "10")):
        form.find_element(By.NAME, field).send_keys(value)
    assert submit_and_wait(shop, form.find_element(By.TAG_NAME, "button")) == f"Added {name}"
    return name


def test_home_page_lists_seeded_products(shop):
    assert shop.title == "Mini Shop"
    assert "$89.99" in product_row(shop, "Mechanical Keyboard").text


def test_added_product_is_saved(shop, product):
    shop.refresh()
    assert "$12.50" in product_row(shop, product).text
    assert stock(shop, product) == 10


def test_order_reduces_stock_and_appears_in_orders(shop, product):
    assert order(shop, product, 3) == "Order placed"
    assert stock(shop, product) == 7
    latest = shop.find_element(By.CSS_SELECTOR, "#orders tbody tr").text
    assert product in latest
    assert "$37.50" in latest


def test_order_above_stock_is_refused(shop, product):
    assert order(shop, product, 11) == "only 10 left in stock"
    assert stock(shop, product) == 10
    assert product not in shop.find_element(By.ID, "orders").text


def test_browser_blocks_zero_quantity(shop, product):
    field = product_row(shop, product).find_element(By.NAME, "quantity")
    field.clear()
    field.send_keys("0")
    assert not shop.execute_script("return arguments[0].checkValidity()", field)
