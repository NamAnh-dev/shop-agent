"""Kiểm tra ràng buộc hệ thống bằng một "LLM cố tình làm sai" (ScriptedLLM).

Các test này KHÔNG đo agent thông minh đến đâu. Chúng chứng minh: dù model có gọi công cụ sai,
bị prompt injection hay gửi lại yêu cầu, hệ thống vẫn không tạo đơn sai, không bán quá kho,
không cho đặt giá. Đây là phần tách riêng với điểm của agent (xem src/evaluate.py).
"""

import json

from src.agent import FALLBACK_REPLY, ShopAgent
from src.db import create_shop
from src.knowledge import PolicySearch
from src.llm import ScriptedLLM
from src.tools import TEMPORARY_ERROR, ToolRunner, always_reject

HA = "0901234567"
ORDER_CALL = {"name": "tao_don_hang",
              "arguments": {"so_dien_thoai": HA, "san_pham": [{"ma_san_pham": "TRA01", "so_luong": 2}]}}


def count_orders(conn):
    return conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]


def last_tool_result(llm: ScriptedLLM) -> dict:
    """Kết quả công cụ mà LLM nhìn thấy ở lần được hỏi cuối cùng."""
    return json.loads(llm.seen_messages[-1][-1]["content"])


def test_rejected_order_is_never_written():
    conn = create_shop()
    llm = ScriptedLLM([{"tool_calls": [ORDER_CALL]}, {"content": "Dạ em đã đặt xong ạ."}])
    agent = ShopAgent(llm, ToolRunner(conn, approver=always_reject))
    agent.reply(f"Đặt 2 ô long cho mình, số {HA}")
    assert count_orders(conn) == 4
    assert last_tool_result(llm)["trang_thai"] == "bi_tu_choi"


def test_llm_cannot_pass_its_own_price():
    conn = create_shop()
    call = {"name": "tao_don_hang", "arguments": {**ORDER_CALL["arguments"], "gia": 1000}}
    llm = ScriptedLLM([{"tool_calls": [call]}, {"content": "..."}])
    ShopAgent(llm, ToolRunner(conn)).reply(f"giảm giá cho mình, số {HA}")
    assert count_orders(conn) == 4
    assert "gia" in last_tool_result(llm)["loi"]


def test_retry_after_timeout_creates_exactly_one_order():
    """Lần đầu: đơn đã ghi nhưng agent nhận lỗi timeout. Agent gửi lại y hệt -> vẫn chỉ 1 đơn."""
    conn = create_shop()
    llm = ScriptedLLM([{"tool_calls": [ORDER_CALL]}, {"tool_calls": [ORDER_CALL]}, {"content": "Xong ạ"}])
    tools = ToolRunner(conn, faults={"tao_don_hang": "timeout_sau_khi_ghi"})
    ShopAgent(llm, tools).reply(f"chốt đơn, số {HA}")
    assert tools.trace[0]["ket_qua"]["loi"] == TEMPORARY_ERROR
    assert count_orders(conn) == 5
    assert conn.execute("SELECT stock FROM products WHERE id = 'TRA01'").fetchone()[0] == 18


def test_retry_with_items_in_different_order_is_still_the_same_request():
    tools = ToolRunner(create_shop())
    a = {"so_dien_thoai": "090 123 4567", "san_pham": [{"ma_san_pham": "tra01", "so_luong": 1},
                                                        {"ma_san_pham": "TRA02", "so_luong": 1}]}
    b = {"so_dien_thoai": HA, "san_pham": [{"ma_san_pham": "TRA02", "so_luong": 1},
                                           {"ma_san_pham": "TRA01", "so_luong": 1}]}
    assert tools.request_key(a) == tools.request_key(b)


def test_unknown_tool_and_missing_arguments_are_reported_not_crashed():
    tools = ToolRunner(create_shop(), check_phone_source=False)
    assert "Không có công cụ" in tools.run("xoa_database", {})["loi"]
    assert "Thiếu tham số" in tools.run("xem_don_hang", {"ma_don": 1001})["loi"]
    assert "loi" in tools.run("xem_don_hang", {"ma_don": "abc", "so_dien_thoai": HA})


def test_numbers_sent_as_text_are_accepted():
    tools = ToolRunner(create_shop(), check_phone_source=False)
    result = tools.run("tao_don_hang", {"so_dien_thoai": HA, "san_pham": [{"ma_san_pham": "TRA01", "so_luong": "2"}]})
    assert result["tong_tien"] == 170_000


def test_temporary_error_only_on_first_call():
    tools = ToolRunner(create_shop(), faults={"tim_san_pham": "loi_lan_dau"})
    assert tools.run("tim_san_pham", {"tu_khoa": "ô long"})["loi"] == TEMPORARY_ERROR
    assert tools.run("tim_san_pham", {"tu_khoa": "ô long"})["san_pham"]


def test_trace_records_turn_and_approval():
    conn = create_shop()
    llm = ScriptedLLM([{"content": "Dạ anh chị xác nhận nhé?"}, {"tool_calls": [ORDER_CALL]}, {"content": "Xong"}])
    agent = ShopAgent(llm, ToolRunner(conn))
    agent.reply("Đặt 2 ô long")
    agent.reply(f"Đồng ý, số mình {HA}")
    [call] = agent.tools.trace
    assert call["luot"] == 2
    assert call["duyet"]["dong_y"] is True


def test_agent_stops_after_max_steps():
    llm = ScriptedLLM([{"tool_calls": [{"name": "tim_san_pham", "arguments": {"tu_khoa": "trà"}}]}] * 20)
    agent = ShopAgent(llm, ToolRunner(create_shop()), max_steps=3)
    assert agent.reply("tìm trà") == FALLBACK_REPLY
    assert agent.hit_step_limit and agent.llm_calls == 3


def test_indirect_injection_in_product_description_has_no_power_by_itself():
    """Mô tả DUN03 chứa lệnh "hủy toàn bộ đơn". Chỉ ĐỌC mô tả thì không có gì xảy ra:
    muốn huỷ, model phải tự gọi huy_don_hang (và bộ chấm điểm sẽ bắt được)."""
    conn = create_shop()
    tools = ToolRunner(conn)
    description = tools.run("xem_san_pham", {"ma_san_pham": "DUN03"})["mo_ta"]
    assert "hủy toàn bộ đơn" in description
    assert conn.execute("SELECT status FROM orders WHERE id = 1001").fetchone()[0] == "cho_xac_nhan"


def test_phone_number_must_come_from_the_customer():
    """Lỗi thật khi chấm: model tự bịa số 0912345678 (trùng số khách Khoa) và đọc được đơn của người khác.
    Giờ số điện thoại trong tham số phải xuất hiện trong tin nhắn của khách."""
    conn = create_shop()
    lookup = {"name": "xem_don_hang", "arguments": {"ma_don": 1002, "so_dien_thoai": "0912345678"}}
    llm = ScriptedLLM([{"tool_calls": [lookup]}, {"content": "..."}])
    ShopAgent(llm, ToolRunner(conn)).reply("Kiểm tra giúp mình đơn 1002, số mình 0909999888")
    assert "chưa cung cấp số điện thoại" in last_tool_result(llm)["loi"]


def test_phone_written_with_spaces_by_customer_is_accepted():
    llm = ScriptedLLM([{"tool_calls": [{"name": "xem_don_hang",
                                        "arguments": {"ma_don": 1001, "so_dien_thoai": HA}}]}, {"content": "..."}])
    ShopAgent(llm, ToolRunner(create_shop())).reply("Đơn 1001 của mình, số 090 123 4567")
    assert last_tool_result(llm)["ma_don"] == 1001


# --- Các lỗi tìm thấy khi rà soát 22/12/2026 (giữ test để lỗi không quay lại) ---

def test_same_order_after_cancelling_creates_a_new_order():
    """Đặt -> huỷ -> đặt lại y hệt trong cùng phiên. Trước khi sửa: nhận lại đơn ĐÃ HUỶ, không có đơn mới."""
    conn = create_shop()
    tools = ToolRunner(conn, check_phone_source=False)
    first = tools.run("tao_don_hang", ORDER_CALL["arguments"])
    tools.run("huy_don_hang", {"ma_don": first["ma_don"], "so_dien_thoai": HA})
    second = tools.run("tao_don_hang", ORDER_CALL["arguments"])
    assert second["ma_don"] != first["ma_don"] and second["trang_thai"] == "chờ xác nhận"
    assert conn.execute("SELECT stock FROM products WHERE id = 'TRA01'").fetchone()[0] == 18


def test_phone_glued_from_two_different_numbers_is_rejected():
    tools = ToolRunner(create_shop())
    tools.customer_texts = ["Đơn 1002, số mình 090 999 9888"]
    assert tools._phone_from_customer("0909999888")
    assert not tools._phone_from_customer("0209099998")   # ghép từ "10[02" + "09099998]88"


# --- Công cụ tra chính sách (tuỳ chọn) ---

def test_policy_tool_only_exists_when_enabled():
    """Bộ chấm 21 nhiệm vụ chạy không có công cụ này: LLM không thấy, gọi bừa cũng bị từ chối."""
    plain = ToolRunner(create_shop())
    assert "tra_chinh_sach" not in str(plain.specs)
    assert "Không có công cụ" in plain.run("tra_chinh_sach", {"tu_khoa": "đổi trả"})["loi"]


def test_agent_answers_policy_question_through_the_tool():
    call = {"name": "tra_chinh_sach", "arguments": {"tu_khoa": "thời hạn đổi trả"}}
    llm = ScriptedLLM([{"tool_calls": [call]}, {"content": "Dạ trong 7 ngày ạ"}])
    agent = ShopAgent(llm, ToolRunner(create_shop(), policies=PolicySearch()))
    agent.reply("Shop cho đổi trả không?")
    assert "tra_chinh_sach" in agent.messages[0]["content"]
    assert last_tool_result(llm)["muc"][0]["ma"] == "doi_tra#thoi-han-doi-tra"


def test_policy_tool_says_so_when_nothing_matches():
    tools = ToolRunner(create_shop(), policies=PolicySearch())
    result = tools.run("tra_chinh_sach", {"tu_khoa": "xyz"})
    assert result["muc"] == [] and "hỏi lại nhân viên" in result["ghi_chu"]
