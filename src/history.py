"""Sinh lịch sử bán hàng GIẢ LẬP cho phần phân tích SQL (khoảng 80 ngày, vài trăm đơn).

Dữ liệu là giả (shop không có thật), sinh bằng số ngẫu nhiên có seed cố định nên lần nào chạy cũng ra giống hệt.
Có cài sẵn vài quy luật để các câu SQL có cái mà tìm: cuối tuần bán nhiều hơn, tháng 12 đông khách hơn
(mùa quà Tết), một số khách quay lại mua nhiều lần, khoảng 7% đơn bị huỷ.
"""

import random
from datetime import date, datetime, timedelta

from src.db import PRODUCTS, create_shop

START, END = date(2026, 10, 1), date(2026, 12, 20)
# Độ "được ưa chuộng" của từng sản phẩm (trọng số khi bốc ngẫu nhiên)
POPULARITY = {"TRA01": 10, "TRA02": 8, "TRA03": 1, "TRA04": 2, "TRA05": 7, "CAF01": 12, "CAF02": 5, "CAF03": 4,
              "DUN01": 1, "DUN02": 6, "DUN03": 3, "BAN01": 5}
LAST_NAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi"]
FIRST_NAMES = ["An", "Bình", "Chi", "Dũng", "Giang", "Hà", "Hùng", "Lan", "Linh", "Minh", "Nam", "Ngọc", "Phúc",
               "Quân", "Thảo", "Trang", "Tú", "Vy"]


def build_history(path: str, seed: int = 2026, n_customers: int = 80):
    rng = random.Random(seed)
    conn = create_shop(path)
    conn.execute("DELETE FROM order_items")
    conn.execute("DELETE FROM orders")
    conn.execute("DELETE FROM customers")

    for i in range(1, n_customers + 1):
        name = f"{rng.choice(LAST_NAMES)} {rng.choice(FIRST_NAMES)}"
        conn.execute("INSERT INTO customers VALUES (?, ?, ?)", (i, name, f"09{i:08d}"))
    # 20% khách "ruột" được chọn nhiều hơn hẳn -> có khách quay lại
    customer_weights = [8 if i <= n_customers // 5 else 1 for i in range(1, n_customers + 1)]
    prices = {p[0]: p[3] for p in PRODUCTS}

    order_id = 1
    day = START
    while day <= END:
        base = 4 if day.month < 12 else 7
        n_orders = rng.randint(0, base) + (3 if day.weekday() >= 5 else 0)
        for _ in range(n_orders):
            customer = rng.choices(range(1, n_customers + 1), weights=customer_weights)[0]
            n_lines = rng.choice([1, 1, 1, 2, 2, 3])
            products = rng.sample(list(POPULARITY), k=n_lines, counts=list(POPULARITY.values()))
            lines = {p: rng.choice([1, 1, 2, 3]) for p in products}
            created = datetime(day.year, day.month, day.day, rng.randint(7, 22), rng.randint(0, 59))
            age = (END - day).days
            if rng.random() < 0.07:
                status = "da_huy"
            elif age <= 2:
                status = rng.choice(["cho_xac_nhan", "dang_giao"])
            else:
                status = "da_giao"
            total = sum(prices[p] * q for p, q in lines.items())
            conn.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, NULL)",
                         (order_id, customer, status, created.strftime("%Y-%m-%d %H:%M"), total))
            conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?)",
                             [(order_id, p, q, prices[p]) for p, q in lines.items()])
            order_id += 1
        day += timedelta(days=1)
    return conn


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.stdout.reconfigure(encoding="utf-8")
    out = Path("data/lich_su.db")
    out.parent.mkdir(exist_ok=True)
    out.unlink(missing_ok=True)
    conn = build_history(str(out))
    n = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    print(f"Đã tạo {out} với {n} đơn")
