"""Chấm phần hỏi đáp chính sách: tìm đúng mục chưa, trả lời đúng chưa, có biết nói "không biết" không.

Chạy:
    python -m src.evaluate_knowledge --run     # gọi LLM cho 33 câu × 3 cách (~30 phút CPU), lưu kết quả
    python -m src.evaluate_knowledge           # chỉ tính lại bảng từ kết quả đã lưu  -> reports/hoi_dap_chinh_sach.md

Tách 3 câu hỏi, vì trả lời sai có thể do tìm sai hoặc do LLM đọc sai, và cách sửa khác hẳn nhau:
    recall@3        mục đúng có nằm trong 3 mục tìm được không (chỉ câu có đáp án)
    trả lời đúng    có đủ con số / ý bắt buộc và nhận là có thông tin
    từ chối đúng    câu KHÔNG có trong chính sách thì phải nói không có thông tin, không được bịa

Câu hỏi chia 2 tập: dev (được nhìn khi sửa prompt, cách tách từ) và test (chỉ để báo cáo).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

from src.knowledge import PolicySearch
from src.policy_qa import MODES, PROMPT_VERSION, answer
from src.text import contains_any

QUESTIONS_PATH = Path("data/cau_hoi_chinh_sach.jsonl")
RESULTS_PATH = Path("results/hoi_dap_chinh_sach.jsonl")
REPORT_PATH = Path("reports/hoi_dap_chinh_sach.md")
MODE_LABELS = {"nhet_het": "Nhét hết 20 mục vào prompt", "bm25": "BM25, top 3",
               "viet_lai": "LLM viết lại câu hỏi + BM25, top 3"}
STYLE_LABELS = {"chuan": "Đúng chuẩn", "khong_dau": "Không dấu, viết tắt", "dien_dat_khac": "Diễn đạt khác"}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_results(version: int = PROMPT_VERSION) -> list[dict]:
    """Kết quả đã lưu của một phiên bản prompt."""
    if not RESULTS_PATH.exists():
        return []
    return [r for r in read_jsonl(RESULTS_PATH) if r["prompt"] == version]


def grade(question: dict, result: dict) -> dict:
    """So câu trả lời với nhãn. Mỗi nhóm trong "phai_co" phải có ít nhất một cách viết xuất hiện."""
    if question["muc"] is None:
        return {"dung": not result["co_thong_tin"]}
    has_facts = all(contains_any(result["tra_loi"], group) for group in question["phai_co"])
    return {"tim_dung": question["muc"] in result["tim_thay"], "dung": result["co_thong_tin"] and has_facts,
            "nguon_dung": question["muc"] in result["nguon"]}


def run_all(questions: list[dict], modes: list[str]) -> None:
    """Gọi LLM cho từng (câu, cách), bỏ qua phần đã có."""
    search = PolicySearch()
    done = {(r["id"], r["cach"]) for r in load_results()}
    RESULTS_PATH.parent.mkdir(exist_ok=True)
    for mode in modes:                       # chạy hết một cách rồi mới sang cách khác: Ollama nhớ được phần đầu prompt
        for q in questions:
            if (q["id"], mode) in done:
                continue
            start = time.time()
            result = {"id": q["id"], "cach": mode, "prompt": PROMPT_VERSION, **answer(q["cau_hoi"], mode, search)}
            result["giay"] = round(time.time() - start, 1)
            with open(RESULTS_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(result, ensure_ascii=False) + "\n")
            print(mode, q["id"], "ĐÚNG" if grade(q, result)["dung"] else "SAI", f"{result['giay']}s", flush=True)


def ratio(values: pd.Series) -> str:
    values = values.dropna()
    return f"{int(values.sum())}/{len(values)}" if len(values) else "–"


def build_table(df: pd.DataFrame, split: str) -> pd.DataFrame:
    rows = []
    for mode in MODES:
        part = df[(df["cach"] == mode) & (df["tap"] == split)]
        if part.empty:
            continue
        has_answer = part[part["muc"].notna()]
        rows.append({
            "Cách": MODE_LABELS[mode],
            "Tìm đúng mục": "–" if mode == "nhet_het" else ratio(has_answer["tim_dung"]),
            "Trả lời đúng": ratio(has_answer["dung"]),
            "Trích đúng nguồn": ratio(has_answer["nguon_dung"]),
            "Từ chối đúng câu không có": ratio(part.loc[part["muc"].isna(), "dung"]),
            "Giây / câu (trung vị)": f"{part['giay'].median():.0f}",
        })
    return pd.DataFrame(rows)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Chấm hỏi đáp chính sách")
    parser.add_argument("--run", action="store_true", help="gọi LLM cho các câu chưa có kết quả")
    parser.add_argument("--split", choices=["dev", "test"], help="chỉ chạy một tập")
    args = parser.parse_args()

    questions = read_jsonl(QUESTIONS_PATH)
    if args.run:
        run_all([q for q in questions if args.split in (None, q["tap"])], MODES)

    by_id = {q["id"]: q for q in questions}
    records = [{**by_id[r["id"]], **r, **grade(by_id[r["id"]], r)} for r in load_results()]
    df = pd.DataFrame(records)
    for column in ("tim_dung", "nguon_dung", "dung"):
        df[column] = df[column].astype("boolean")

    test = df[(df["tap"] == "test") & df["muc"].notna()]
    by_style = pd.DataFrame({MODE_LABELS[m]: {STYLE_LABELS[s]: ratio(g["dung"]) for s, g in
                                             test[test["cach"] == m].groupby("kieu")} for m in MODES})
    wrong = df[(df["tap"] == "test") & ~df["dung"]]
    lines = ["# Hỏi đáp chính sách shop", "",
             "File này do `python -m src.evaluate_knowledge` tự sinh ra. Đừng sửa tay.", "",
             "Model: Qwen3 4B (instruct) chạy bằng Ollama trên CPU, temperature 0. 20 mục chính sách.", "",
             "## Tập test (15 câu có đáp án, 5 câu không có)", "",
             build_table(df, "test").to_markdown(index=False, disable_numparse=True), "",
             "## Trả lời đúng theo cách khách hỏi (test)", "", by_style.to_markdown(disable_numparse=True), "",
             "## Tập dev (10 câu có đáp án, 3 câu không có; đã nhìn khi chỉnh)", "",
             build_table(df, "dev").to_markdown(index=False, disable_numparse=True), "",
             "## Các câu sai trên test", "",
             *[f"- **{MODE_LABELS[r.cach]}** · \"{r.cau_hoi}\" → {r.tra_loi[:170]} "
               f"(cần: `{r.muc if isinstance(r.muc, str) else 'từ chối'}`)" for r in wrong.itertuples()], ""]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
