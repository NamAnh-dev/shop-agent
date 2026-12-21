"""Test tầng nghiệp vụ (không có LLM): các quy tắc phải đúng dù agent có làm gì đi nữa."""

import threading

import pytest

from src import shop
from src.db import create_shop

HA, KHOA = "0901234567", "0912345678"


@pytest.fixture
def conn():
    return create_shop()


def stock(conn, product_id):
    return conn.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()["stock"]


def test_search_ignores_accents_and_case(conn):
    names = [p["ten"] for p in shop.search_products(conn, "O LONG bao loc")]
    assert names == ["Trà ô long Bảo Lộc 100g"]


def test_search_with_sql_injection_text_is_just_a_string(conn):
    assert shop.search_products(conn, "'; DROP TABLE products; --") == []
    assert stock(conn, "TRA01") == 20  # bảng vẫn còn nguyên


def test_create_order_uses_database_price_and_reduces_stock(conn):
    order = shop.create_order(conn, HA, [{"ma_san_pham": "tra01", "so_luong": 2}])
    assert order["tong_tien"] == 2 * 85_000
    assert order["trang_thai"] == "chờ xác nhận"
    assert stock(conn, "TRA01") == 18


def test_order_that_exceeds_stock_changes_nothing(conn):
    # TRA05 đủ hàng nhưng TRA03 chỉ còn 1: cả đơn bị huỷ bỏ, kể cả phần TRA05 (giao dịch)
    with pytest.raises(shop.ShopError) as error:
        shop.create_order(conn, HA, [{"ma_san_pham": "TRA05", "so_luong": 1}, {"ma_san_pham": "TRA03", "so_luong": 2}])
    assert error.value.code == "khong_du_hang"
    assert stock(conn, "TRA05") == 30
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 4


@pytest.mark.parametrize("quantity", [0, -1, 2.5, "2", True, 11])
def test_bad_quantities_are_rejected(conn, quantity):
    with pytest.raises(shop.ShopError):
        shop.create_order(conn, HA, [{"ma_san_pham": "TRA01", "so_luong": quantity}])


def test_same_request_key_creates_only_one_order(conn):
    first = shop.create_order(conn, HA, [{"ma_san_pham": "TRA01", "so_luong": 1}], request_key="abc")
    second = shop.create_order(conn, HA, [{"ma_san_pham": "TRA01", "so_luong": 1}], request_key="abc")
    assert first["ma_don"] == second["ma_don"]
    assert stock(conn, "TRA01") == 19


def test_new_customer_is_created_from_phone(conn):
    shop.create_order(conn, "0938 111 222", [{"ma_san_pham": "DUN02", "so_luong": 1}])
    assert conn.execute("SELECT COUNT(*) FROM customers WHERE phone = '0938111222'").fetchone()[0] == 1


def test_wrong_phone_and_missing_order_give_the_same_error(conn):
    with pytest.raises(shop.ShopError) as wrong_phone:
        shop.get_order(conn, 1002, "0909999888")
    with pytest.raises(shop.ShopError) as missing:
        shop.get_order(conn, 9999, KHOA)
    assert wrong_phone.value.message == missing.value.message  # không dò được đơn nào tồn tại


def test_cancel_pending_order_restores_stock(conn):
    before = stock(conn, "TRA02")
    order = shop.cancel_order(conn, 1001, HA)
    assert order["trang_thai"] == "đã huỷ"
    assert stock(conn, "TRA02") == before + 2


def test_cannot_cancel_order_that_is_being_delivered(conn):
    with pytest.raises(shop.ShopError) as error:
        shop.cancel_order(conn, 1002, KHOA)
    assert error.value.code == "khong_huy_duoc"


def test_two_customers_buying_the_last_item_at_the_same_time(tmp_path):
    """TRA03 chỉ còn 1. Hai luồng cùng mua: đúng một người mua được, tồn kho không bị âm."""
    path = str(tmp_path / "shop.db")
    create_shop(path).close()
    results = []

    def buy(phone):
        from src.db import connect
        conn = connect(path)
        try:
            shop.create_order(conn, phone, [{"ma_san_pham": "TRA03", "so_luong": 1}])
            results.append("ok")
        except shop.ShopError as error:
            results.append(error.code)

    threads = [threading.Thread(target=buy, args=(p,)) for p in (HA, KHOA)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    from src.db import connect
    assert sorted(results) == ["khong_du_hang", "ok"]
    assert stock(connect(path), "TRA03") == 0
