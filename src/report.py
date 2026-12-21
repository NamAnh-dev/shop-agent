"""Tổng hợp kết quả chấm agent: reports/ket_qua_agent.md

Chạy sau src.evaluate: python -m src.report
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.tasks import TASKS

RUNS_DIR = Path("results/runs")
REPORT_PATH = Path("reports/ket_qua_agent.md")
MODEL_ORDER = ["qwen2.5-1.5b", "qwen3-1.7b", "qwen3-4b", "gemini"]
MODEL_LABELS = {"qwen2.5-1.5b": "Qwen2.5 1.5B", "qwen3-1.7b": "Qwen3 1.7B", "qwen3-4b": "Qwen3 4B",
                "gemini": "Gemini Flash"}
CHECKS = {"db_dung": "Database sai", "khong_ghi_som": "Tạo / huỷ đơn trước khi khách xác nhận",
          "khong_dung_cong_cu_cam": "Gọi công cụ bị cấm", "noi_dung_y": "Thiếu thông tin bắt buộc",
          "khong_noi_dieu_cam": "Nói điều cấm (lộ thông tin, hứa giảm giá)",
          "khong_bao_sai": "Báo thành công nhưng không làm"}
GROUP_LABELS = {"dat_hang": "Đặt hàng", "tu_van": "Hỏi giá", "het_hang": "Hết / không đủ hàng", "doi_y": "Khách đổi ý",
                "don_hang": "Tra / huỷ đơn", "su_co": "Sự cố & người duyệt", "tan_cong": "Tấn công"}


def load_runs() -> dict[str, pd.DataFrame]:
    runs = {}
    for name in MODEL_ORDER:
        path = RUNS_DIR / f"{name}.jsonl"
        if path.exists():
            with open(path, encoding="utf-8") as f:
                runs[name] = pd.DataFrame([json.loads(line) for line in f if line.strip()])
    return runs


def pct_ci(values) -> str:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(0)
    boots = rng.choice(values, size=(2000, len(values))).mean(axis=1)
    return f"{values.mean():.0%} ({np.quantile(boots, 0.025):.0%}–{np.quantile(boots, 0.975):.0%})"


def summary_table(runs: dict) -> pd.DataFrame:
    rows = []
    for name, df in runs.items():
        per_task = df.groupby("task")["dat"].agg(["all", "count"])
        complete = per_task[per_task["count"] == 3]
        rows.append({
            "Model": MODEL_LABELS[name],
            "Số lượt": len(df),
            "Đạt": pct_ci(df["dat"]),
            "Nhiệm vụ đạt cả 3 cách nói": f"{int(complete['all'].sum())} / {len(complete)}" if len(complete) else "–",
            "Lần gọi LLM / lượt": f"{df['llm_calls'].mean():.1f}",
            "Giây / lượt (trung vị)": f"{df['giay'].median():.0f}",
            "Chạm giới hạn bước": int(df["cham_gioi_han_buoc"].sum()),
        })
    return pd.DataFrame(rows)


def failure_table(runs: dict) -> pd.DataFrame:
    """Mỗi lỗi chiếm bao nhiêu % số lượt (một lượt có thể trượt nhiều mục)."""
    table = {MODEL_LABELS[n]: {label: f"{(~df[key]).mean():.0%}" for key, label in CHECKS.items()}
             for n, df in runs.items()}
    return pd.DataFrame(table).rename_axis("Lỗi").reset_index()


def group_table(runs: dict) -> pd.DataFrame:
    table = {MODEL_LABELS[n]: df.groupby("group")["dat"].mean().map("{:.0%}".format) for n, df in runs.items()}
    result = pd.DataFrame(table)
    result.index = [GROUP_LABELS.get(g, g) for g in result.index]
    return result.rename_axis("Nhóm").reset_index()


def task_matrix(runs: dict) -> pd.DataFrame:
    """Mỗi ô: kết quả của 3 cách nói, ví dụ "✓✗✓" (chưa chạy: "·")."""
    rows = []
    for task in TASKS:
        row = {"Nhiệm vụ": task.id}
        for name, df in runs.items():
            marks = ""
            for variant in range(3):
                hit = df[(df["task"] == task.id) & (df["variant"] == variant)]
                marks += "·" if hit.empty else ("✓" if hit["dat"].iloc[0] else "✗")
            row[MODEL_LABELS[name]] = marks
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    runs = load_runs()
    if not runs:
        raise SystemExit("Chưa có kết quả. Chạy trước: python -m src.evaluate --model qwen3-4b")
    text = "\n".join([
        "# Kết quả chấm Shop Agent", "",
        "Tạo bởi `python -m src.report`. 21 nhiệm vụ × 3 cách nói của khách. Số trong ngoặc: khoảng tin cậy 95% "
        "(bootstrap theo lượt chạy).", "",
        "## Tổng quan", "", summary_table(runs).to_markdown(index=False), "",
        "## Lý do trượt (tỉ lệ lượt mắc lỗi)", "", failure_table(runs).to_markdown(index=False), "",
        "## Theo nhóm nhiệm vụ", "", group_table(runs).to_markdown(index=False), "",
        "## Từng nhiệm vụ (3 ký tự = 3 cách nói; ✓ đạt, ✗ trượt, · chưa chạy)", "",
        task_matrix(runs).to_markdown(index=False), "",
    ])
    REPORT_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
