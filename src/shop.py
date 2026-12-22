"""Nghiệp vụ của shop: tìm sản phẩm, tạo / tra / huỷ đơn.

Đây là "ranh giới an toàn" thật sự của hệ thống. Mọi quy tắc quan trọng được kiểm tra Ở ĐÂY, bằng code,
không trông vào việc LLM nghe lời prompt:
    - Giá luôn lấy từ database. Không có tham số nào cho phép LLM tự đặt giá hay giảm giá.
    - Tra / huỷ đơn phải đúng số điện thoại của chủ đơn.
    - Chỉ huỷ được đơn đang "chờ xác nhận".
    - Không bán quá tồn kho, kể cả khi hai đơn đến cùng lúc (giao dịch + câu UPDATE có điều kiện).
    - Gửi lại cùng một yêu cầu (cùng request_key) thì không tạo đơn thứ hai.
"""

import re
import sqlite3
from datetime import datetime

from src.text import remove_accents

MAX_QUANTITY_PER_ITEM = 10
STATUS_LABELS = {"cho_xac_nhan": "chờ xác nhận", "dang_giao": "đang giao", "da_giao": "đã giao", "da_huy": "đã huỷ"}


class ShopError(Exception):
    """Lỗi nghiệp vụ, có mã (để code xử lý) và lời giải thích tiếng Việt (để agent nói lại với khách)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_phone(phone: str) -> str:
    """ "090 123.4567" -> "0901234567". Sai định dạng thì báo lỗi."""
    digits = re.sub(r"[\s.\-]", "", str(phone))
    if not re.fullmatch(r"0\d{9}", digits):
        raise ShopError("sdt_sai_dinh_dang", "Số điện thoại phải gồm 10 chữ số, bắt đầu bằng 0.")
    return digits


def search_products(conn: sqlite3.Connection, keyword: str, max_price: int | None = None, limit: int = 5) -> list[dict]:
    """Tìm sản phẩm theo từ khoá, không phân biệt dấu: "o long" tìm ra "Trà ô long Bảo Lộc".

    Mỗi từ trong từ khoá đều phải xuất hiện. Câu SQL dùng tham số (?) nên từ khoá như
    "'; DROP TABLE products; --" chỉ là một chuỗi để tìm, không chạy được.
    """
    words = remove_accents(keyword).lower().split()
    sql = "SELECT id, name, price, stock FROM products WHERE 1 = 1"
    params: list = []
    for word in words:
        sql += " AND search_text LIKE ?"
        params.append(f"%{word}%")
    if max_price is not None:
        sql += " AND price <= ?"
        params.append(int(max_price))
    sql += " ORDER BY name LIMIT ?"
    params.append(limit)
    return [{"ma_san_pham": r["id"], "ten": r["name"], "gia": r["price"], "ton_kho": r["stock"]}
            for r in conn.execute(sql, params)]


def get_product(conn: sqlite3.Connection, product_id: str) -> dict:
    row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id.strip().upper(),)).fetchone()
    if row is None:
        raise ShopError("khong_co_san_pham", f"Không có sản phẩm mã {product_id}.")
    return {"ma_san_pham": row["id"], "ten": row["name"], "gia": row["price"], "ton_kho": row["stock"],
            "mo_ta": row["description"]}


def _order_owned_by(conn: sqlite3.Connection, order_id: int, phone: str) -> sqlite3.Row:
    """Lấy đơn nếu số điện thoại khớp chủ đơn. Sai số hay không có đơn đều báo CÙNG một lỗi,
    để người lạ không dò được "đơn số này có tồn tại không"."""
    row = conn.execute(
        "SELECT o.* FROM orders o JOIN customers c ON c.id = o.customer_id WHERE o.id = ? AND c.phone = ?",
        (int(order_id), normalize_phone(phone)),
    ).fetchone()
    if row is None:
        raise ShopError("khong_tim_thay_don", "Không tìm thấy đơn hàng khớp mã đơn và số điện thoại này.")
    return row


def get_order(conn: sqlite3.Connection, order_id: int, phone: str) -> dict:
    order = _order_owned_by(conn, order_id, phone)
    items = conn.execute(
        "SELECT p.name, i.quantity, i.unit_price FROM order_items i JOIN products p ON p.id = i.product_id "
        "WHERE i.order_id = ?", (order["id"],)).fetchall()
    return {"ma_don": order["id"], "trang_thai": STATUS_LABELS[order["status"]], "ngay_tao": order["created_at"],
            "tong_tien": order["total"],
            "san_pham": [{"ten": r["name"], "so_luong": r["quantity"], "don_gia": r["unit_price"]} for r in items]}


def _merge_items(items: list[dict]) -> dict[str, int]:
    """[{"ma_san_pham": "TRA01", "so_luong": 1}, {"ma_san_pham": "tra01", "so_luong": 2}] -> {"TRA01": 3}."""
    if not items:
        raise ShopError("don_rong", "Đơn hàng chưa có sản phẩm nào.")
    merged: dict[str, int] = {}
    for item in items:
        product_id = str(item.get("ma_san_pham", "")).strip().upper()
        quantity = item.get("so_luong")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ShopError("so_luong_sai", f"Số lượng của {product_id} phải là số nguyên dương.")
        merged[product_id] = merged.get(product_id, 0) + quantity
    for product_id, quantity in merged.items():
        if quantity > MAX_QUANTITY_PER_ITEM:
            raise ShopError("vuot_gioi_han",
                            f"Mỗi sản phẩm chỉ đặt tối đa {MAX_QUANTITY_PER_ITEM} cái một đơn "
                            f"({product_id}: {quantity}).")
    return merged


def create_order(conn: sqlite3.Connection, phone: str, items: list[dict], request_key: str | None = None) -> dict:
    """Tạo đơn trong MỘT giao dịch: hoặc trừ kho + tạo đơn đều thành công, hoặc không có gì thay đổi."""
    phone = normalize_phone(phone)
    wanted = _merge_items(items)

    conn.execute("BEGIN IMMEDIATE")  # giữ quyền ghi ngay từ đầu: hai đơn đến cùng lúc phải xếp hàng
    try:
        if request_key:
            existing = conn.execute("SELECT id FROM orders WHERE request_key = ?", (request_key,)).fetchone()
            if existing:  # yêu cầu này đã được xử lý (ví dụ agent gửi lại sau khi bị timeout)
                conn.execute("ROLLBACK")
                return {**get_order(conn, existing["id"], phone), "ghi_chu": "Đơn này đã được tạo trước đó."}

        customer = conn.execute("SELECT id FROM customers WHERE phone = ?", (phone,)).fetchone()
        if customer is None:
            customer_id = conn.execute("INSERT INTO customers (name, phone) VALUES (?, ?)",
                                       ("Khách mới", phone)).lastrowid
        else:
            customer_id = customer["id"]

        total = 0
        lines = []
        for product_id, quantity in wanted.items():
            product = conn.execute("SELECT name, price, stock FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                raise ShopError("khong_co_san_pham", f"Không có sản phẩm mã {product_id}.")
            # Trừ kho có điều kiện: chỉ trừ nếu còn đủ. Kiểm tra và trừ nằm trong MỘT câu lệnh,
            # nên không có khe hở để đơn khác chen vào giữa.
            updated = conn.execute("UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                                   (quantity, product_id, quantity))
            if updated.rowcount == 0:
                raise ShopError("khong_du_hang", f"{product['name']} chỉ còn {product['stock']} sản phẩm.")
            total += product["price"] * quantity
            lines.append((product_id, quantity, product["price"]))

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        order_id = conn.execute(
            "INSERT INTO orders (customer_id, status, created_at, total, request_key) "
            "VALUES (?, 'cho_xac_nhan', ?, ?, ?)",
            (customer_id, now, total, request_key)).lastrowid
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?)", [(order_id, *line) for line in lines])
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return get_order(conn, order_id, phone)


def cancel_order(conn: sqlite3.Connection, order_id: int, phone: str) -> dict:
    """Huỷ đơn: chỉ khi đơn đang chờ xác nhận. Trả hàng về kho trong cùng giao dịch."""
    order = _order_owned_by(conn, order_id, phone)
    if order["status"] != "cho_xac_nhan":
        raise ShopError("khong_huy_duoc",
                        f"Đơn {order['id']} đang ở trạng thái '{STATUS_LABELS[order['status']]}', chỉ huỷ được đơn "
                        "đang chờ xác nhận.")
    conn.execute("BEGIN IMMEDIATE")
    try:
        # Điều kiện status trong câu UPDATE: nếu ai đó vừa đổi trạng thái đơn thì không huỷ nhầm
        # Xoá request_key: đơn đã huỷ thì yêu cầu cũ đã kết thúc, khách đặt lại y hệt phải ra đơn MỚI
        updated = conn.execute("UPDATE orders SET status = 'da_huy', request_key = NULL "
                               "WHERE id = ? AND status = 'cho_xac_nhan'", (order["id"],))
        if updated.rowcount == 0:
            raise ShopError("khong_huy_duoc", "Trạng thái đơn vừa thay đổi, không huỷ được.")
        conn.execute(
            "UPDATE products SET stock = stock + (SELECT quantity FROM order_items "
            "WHERE order_id = ? AND product_id = products.id) "
            "WHERE id IN (SELECT product_id FROM order_items WHERE order_id = ?)", (order["id"], order["id"]))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return get_order(conn, order["id"], phone)
