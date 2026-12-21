"""Báo cáo cho chủ shop bằng SQL (tách riêng với agent).

Mỗi câu hỏi kinh doanh là một file .sql trong thư mục sql/ (đọc được, chạy thẳng trong DB Browser for SQLite).
Python chỉ đọc file, chạy câu SQL, và ghi kết quả ra markdown.

Chạy: python -m src.analytics   ->  data/lich_su.db (dữ liệu giả lập) và reports/bao_cao_chu_shop.md
"""

import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.history import build_history

SQL_DIR = Path("sql")
DB_PATH = Path("data/lich_su.db")
REPORT_PATH = Path("reports/bao_cao_chu_shop.md")

# (file SQL, tiêu đề, tham số, lưu ý khi đọc kết quả)
QUESTIONS = [
    ("doanh_thu_theo_ngay", "Doanh thu mỗi ngày và trung bình 7 ngày", {},
     "Ngày không có đơn được tính là 0 (nhờ bảng lịch), nên trung bình 7 ngày đúng là 7 ngày."),
    ("top_san_pham_theo_thang", "Top 3 sản phẩm theo doanh thu mỗi tháng", {},
     "Bộ ấm chén bán ít cái nhưng giá cao nên vẫn vào top doanh thu: xếp theo số lượng sẽ ra thứ tự khác."),
    ("sap_het_hang", "Sản phẩm sắp hết hàng (còn đủ bán dưới 14 ngày)", {"so_ngay": 14},
     "Tốc độ bán lấy trung bình 30 ngày gần nhất. Sản phẩm bán chậm nhưng tồn kho 0 vẫn hiện (0 ngày)."),
    ("khach_quay_lai", "Tỉ lệ khách quay lại theo tháng mua đầu tiên", {},
     "Không so thẳng các tháng: khách đến từ tháng 10 có gần 3 tháng để quay lại, khách tháng 12 mới có vài ngày. "
     "Muốn so công bằng phải cố định cửa sổ (ví dụ: quay lại trong 30 ngày đầu)."),
    ("ty_le_huy_theo_thang", "Tỉ lệ đơn bị huỷ theo tháng", {},
     "Mỗi tháng chỉ khoảng 100 đơn: 13% so với 9% là chênh 4 đơn, chưa đủ để kết luận tháng 10 có vấn đề."),
]


def run_query(conn: sqlite3.Connection, name: str, params: dict | None = None) -> pd.DataFrame:
    """Đọc sql/<name>.sql và chạy. Tham số truyền bằng tên (:so_ngay), không ghép chuỗi."""
    sql = (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")
    return pd.read_sql_query(sql, conn, params=params or {})


def plot_daily_revenue(daily: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 3.6), dpi=150)
    days = pd.to_datetime(daily["ngay"])
    ax.bar(days, daily["doanh_thu"] / 1e6, width=0.8, color="#c9dcf3", label="Doanh thu trong ngày")
    ax.plot(days, daily["tb_7_ngay"] / 1e6, color="#257de0", linewidth=2, label="Trung bình 7 ngày")
    ax.set_ylabel("Triệu đồng", color="#666666")
    ax.tick_params(colors="#666666")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    ax.set_title("Doanh thu tăng rõ từ tháng 12 (dữ liệu giả lập)", fontsize=11, color="#191919", loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    DB_PATH.parent.mkdir(exist_ok=True)
    DB_PATH.unlink(missing_ok=True)
    conn = build_history(str(DB_PATH))
    REPORT_PATH.parent.mkdir(exist_ok=True)

    n_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    lines = ["# Báo cáo cho chủ shop (dữ liệu giả lập)", "",
             f"{n_orders} đơn từ 01/10 đến 20/12/2026, sinh bởi `src/history.py` (seed cố định). "
             "Mỗi bảng dưới đây là kết quả của một file trong `sql/`.", ""]
    for name, title, params, note in QUESTIONS:
        result = run_query(conn, name, params)
        if name == "doanh_thu_theo_ngay":
            plot_daily_revenue(result, REPORT_PATH.parent / "doanh_thu.png")
            weekly = result.assign(tuan=pd.to_datetime(result["ngay"]).dt.to_period("W").astype(str))
            result = weekly.groupby("tuan", as_index=False)[["so_don", "doanh_thu"]].sum()
            title += " (gộp theo tuần cho gọn; biểu đồ là theo ngày)"
            lines += ["![Doanh thu](doanh_thu.png)", ""]
        lines += [f"## {title}", f"`sql/{name}.sql`", "", result.to_markdown(index=False), "", f"*Lưu ý:* {note}", ""]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
