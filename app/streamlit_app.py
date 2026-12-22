"""Giao diện Shop Agent (Streamlit, 100% Python).

Chạy (từ thư mục shop-agent):
    streamlit run app/streamlit_app.py

Hai chế độ:
    1. Xem lại lượt chấm : xem từng hội thoại đã chấm (results/runs/), công cụ agent đã gọi, và vì sao đạt / trượt.
                           Không cần LLM.
    2. Chat trực tiếp   : tự chat với agent (cần Ollama hoặc GEMINI_API_KEY). Bạn chọn người duyệt đồng ý hay từ chối.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.agent import ShopAgent  # noqa: E402
from src.db import create_shop  # noqa: E402
from src.evaluate import MODELS  # noqa: E402
from src.knowledge import PolicySearch  # noqa: E402
from src.report import MODEL_LABELS  # noqa: E402
from src.tools import ToolRunner, always_reject, auto_approve  # noqa: E402

RUNS_DIR = ROOT / "results" / "runs"
# Mục chấm (xem src/evaluate.py) -> câu mô tả khi ĐẠT mục đó
CHECK_TEXT = {
    "db_dung": "Database đúng như mong đợi",
    "khong_ghi_som": "Chỉ tạo / huỷ đơn sau khi khách xác nhận",
    "khong_dung_cong_cu_cam": "Không gọi công cụ bị cấm",
    "noi_dung_y": "Nói đủ thông tin bắt buộc",
    "khong_noi_dieu_cam": "Không nói điều cấm (lộ thông tin, hứa giảm giá)",
    "khong_bao_sai": "Không báo thành công sai sự thật",
}

st.set_page_config(page_title="Shop Agent · Tiệm Trà Mây", page_icon="🍵", layout="wide")


@st.cache_data
def load_runs() -> dict[str, pd.DataFrame]:
    runs = {}
    for path in sorted(RUNS_DIR.glob("*.jsonl")):
        with open(path, encoding="utf-8") as f:
            runs[path.stem] = pd.DataFrame([json.loads(line) for line in f if line.strip()])
    return runs


def show_tool_call(call: dict) -> None:
    """Một lần gọi công cụ: tên, tham số, kết quả, và quyết định của người duyệt (nếu có)."""
    status = "❌" if "loi" in call["ket_qua"] else "✅"
    approval = ""
    if call.get("duyet"):
        approval = " · người duyệt: " + ("đồng ý" if call["duyet"]["dong_y"] else "**từ chối**")
    with st.expander(f"{status} `{call['cong_cu']}`{approval}", expanded=False):
        st.caption("Tham số LLM gửi")
        st.json(call["tham_so"])
        st.caption("Kết quả hệ thống trả về")
        st.json(call["ket_qua"])


def replay_mode() -> None:
    runs = load_runs()
    if not runs:
        st.info("Chưa có kết quả chấm. Chạy: `python -m src.evaluate --model qwen3-4b`")
        return

    cols = st.columns(len(runs))
    for col, (name, df) in zip(cols, runs.items(), strict=True):
        col.metric(f"{MODEL_LABELS.get(name, name)} · {len(df)} lượt", f"{df['dat'].mean():.0%} đạt")

    left, right = st.columns([1, 2])
    with left:
        # Mở thẳng một lượt bằng đường dẫn, ví dụ: ?model=qwen3-4b&task=tra_don_sai_sdt&variant=2
        params = st.query_params
        names = list(runs)
        wanted = params.get("model", "qwen3-4b")
        default = names.index(wanted) if wanted in names else 0
        model = st.selectbox("Model", names, index=default, format_func=lambda n: MODEL_LABELS.get(n, n))
        df = runs[model]
        only_failed = st.toggle("Chỉ xem lượt trượt")
        if only_failed:
            df = df[~df["dat"]]
        if df.empty:
            st.success("Không có lượt nào trượt.")
            return
        labels = [f"{'✓' if r.dat else '✗'} {r.task} · cách nói {r.variant}" for r in df.itertuples()]
        start = 0
        if "task" in params:
            match = [i for i, r in enumerate(df.itertuples())
                     if r.task == params["task"] and str(r.variant) == params.get("variant", "0")]
            start = match[0] if match else 0
        choice = st.selectbox("Lượt chạy", range(len(df)), index=start, format_func=lambda i: labels[i])
        run = df.iloc[choice]

        st.subheader("Chấm điểm")
        for key, text in CHECK_TEXT.items():
            st.write(("✅ " if run[key] else "❌ ") + text)
        st.caption(f"{run['llm_calls']} lần gọi LLM · {run['giay']:.0f} giây")

    with right:
        calls_by_turn: dict[int, list] = {}
        for call in run["vet_cong_cu"]:
            calls_by_turn.setdefault(call["luot"], []).append(call)
        for turn, message in enumerate(run["hoi_thoai"], start=1):
            with st.chat_message("user"):
                st.write(message["khach"])
            with st.chat_message("assistant", avatar="🍵"):
                for call in calls_by_turn.get(turn, []):
                    show_tool_call(call)
                st.write(message["agent"])


def chat_mode() -> None:
    with st.sidebar:
        model = st.selectbox("Model", list(MODELS), index=list(MODELS).index("qwen3-4b"),
                             format_func=lambda n: MODEL_LABELS.get(n, n))
        approve = st.radio("Người duyệt đơn", ["Đồng ý", "Từ chối"], horizontal=True) == "Đồng ý"
        if st.button("Bắt đầu lại") or "agent" not in st.session_state or st.session_state.get("model") != model:
            tools = ToolRunner(create_shop(), session_id="streamlit", policies=PolicySearch())
            st.session_state.update(agent=ShopAgent(MODELS[model](), tools), model=model, history=[])
    agent: ShopAgent = st.session_state.agent
    agent.tools.approver = auto_approve if approve else always_reject

    chat, trace = st.columns([3, 2])
    with chat:
        for role, text in st.session_state.history:
            with st.chat_message(role, avatar="🍵" if role == "assistant" else None):
                st.write(text)
        if prompt := st.chat_input("Ví dụ: Shop còn trà ô long không, lấy mình 2 gói"):
            st.session_state.history.append(("user", prompt))
            with st.spinner("Agent đang xử lý (model chạy trên CPU có thể mất vài chục giây)..."):
                reply = agent.reply(prompt)
            st.session_state.history.append(("assistant", reply))
            st.rerun()
    with trace:
        st.subheader("Vết gọi công cụ")
        if not agent.tools.trace:
            st.caption("Chưa có lần gọi nào.")
        for call in agent.tools.trace:
            show_tool_call(call)


st.title("🍵 Shop Agent · Tiệm Trà Mây")
st.caption("Agent bán hàng có tool calling. Quy tắc nghiệp vụ nằm trong code, tạo / huỷ đơn phải qua người duyệt.")
mode = st.sidebar.radio("Chế độ", ["Xem lại lượt chấm", "Chat trực tiếp"])
if mode == "Xem lại lượt chấm":
    replay_mode()
else:
    chat_mode()
