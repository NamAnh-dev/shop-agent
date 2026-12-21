"""Test các câu SQL trên database mẫu nhỏ (4 đơn, đều trong tháng 12): kết quả tính tay được.

Đơn mẫu (xem src/db.py):
    1001  Hà    18/12  chờ xác nhận  2 × trà lài   (65.000)  = 130.000
    1002  Khoa  17/12  đang giao     1 × Robusta   (120.000) = 120.000
    1003  Yến   10/12  đã giao       1 × ấm chén   (450.000) = 450.000
    1004  Hà    01/12  đã giao       1 × ô long    (85.000)  =  85.000
"""

import pytest

from src import shop
from src.analytics import run_query
from src.db import create_shop
from src.history import build_history


@pytest.fixture
def conn():
    return create_shop()


def test_daily_revenue_fills_days_without_orders(conn):
    daily = run_query(conn, "doanh_thu_theo_ngay").set_index("ngay")
    assert len(daily) == 18  # 01/12 -> 18/12, kể cả ngày không có đơn
    assert daily.loc["2026-12-01", "doanh_thu"] == 85_000
    assert daily.loc["2026-12-02", "doanh_thu"] == 0
    assert daily.loc["2026-12-02", "tb_7_ngay"] == 42_500  # (85.000 + 0) / 2 ngày


def test_top_products_ranks_by_revenue_within_month(conn):
    top = run_query(conn, "top_san_pham_theo_thang")
    assert list(top["san_pham"]) == ["Bộ ấm chén gốm Bát Tràng", "Trà lài Thái Nguyên 100g",
                                     "Cà phê phin Robusta Buôn Ma Thuột 500g"]
    assert list(top["hang"]) == [1, 2, 3]


def test_low_stock_uses_sales_speed(conn):
    # ấm chén: còn 3, bán 1 trong 30 ngày -> đủ 90 ngày; các món khác đủ hàng trăm ngày
    low = run_query(conn, "sap_het_hang", {"so_ngay": 100})
    assert list(low["ma"]) == ["DUN01"]
    assert low["con_du_ngay"].iloc[0] == 90


def test_repeat_customers_by_first_month(conn):
    cohort = run_query(conn, "khach_quay_lai")
    row = cohort.iloc[0]
    assert (row["thang_dau"], row["so_khach"], row["khach_quay_lai"]) == ("2026-12", 3, 1)  # chỉ Hà mua 2 lần


def test_cancel_rate_counts_cancelled_orders(conn):
    shop.cancel_order(conn, 1001, "0901234567")
    rate = run_query(conn, "ty_le_huy_theo_thang").iloc[0]
    assert (rate["so_don"], rate["so_don_huy"], rate["ty_le_huy"]) == (4, 1, 25.0)


def test_history_is_reproducible_and_consistent(tmp_path):
    a = build_history(str(tmp_path / "a.db"))
    b = build_history(str(tmp_path / "b.db"))
    count = "SELECT COUNT(*), SUM(total) FROM orders"
    assert tuple(a.execute(count).fetchone()) == tuple(b.execute(count).fetchone())
    # Tổng tiền của mỗi đơn phải bằng tổng các dòng sản phẩm của nó
    mismatched = a.execute("""
        SELECT COUNT(*) FROM orders o
        WHERE o.total != (SELECT SUM(quantity * unit_price) FROM order_items WHERE order_id = o.id)
    """).fetchone()[0]
    assert mismatched == 0
