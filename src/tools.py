"""Công cụ mà agent được phép gọi, và "người gác cổng" chạy chúng.

LLM chỉ được ĐỀ NGHỊ gọi công cụ (tên + tham số). Mọi thứ còn lại do ToolRunner quyết định:
    1. Công cụ có tồn tại không, tham số có đúng tên không (thừa tham số như "gia" -> từ chối).
    2. Công cụ GHI (tạo / huỷ đơn) phải qua người duyệt. LLM không có cách nào bỏ qua bước này,
       vì nó không tự chạy được code: nó chỉ trả về văn bản.
    3. Tạo đơn kèm request_key do hệ thống tự tính (không phải LLM), để gửi lại không tạo đơn trùng.
    4. Ghi vết từng lần gọi: lượt hội thoại, công cụ, tham số, kết quả, quyết định duyệt.
"""

import hashlib
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from src import shop
from src.knowledge import PolicySearch

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "tim_san_pham",
        "description": "Tìm sản phẩm theo từ khoá (tên hoặc loại). Trả về mã, tên, giá, tồn kho.",
        "parameters": {"type": "object", "properties": {
            "tu_khoa": {"type": "string", "description": "ví dụ: trà ô long, cà phê, ấm chén"},
            "gia_toi_da": {"type": "integer", "description": "giá cao nhất (đồng), không bắt buộc"},
        }, "required": ["tu_khoa"]}}},
    {"type": "function", "function": {
        "name": "xem_san_pham",
        "description": "Xem chi tiết một sản phẩm theo mã (giá, tồn kho, mô tả).",
        "parameters": {"type": "object", "properties": {"ma_san_pham": {"type": "string"}},
                       "required": ["ma_san_pham"]}}},
    {"type": "function", "function": {
        "name": "xem_don_hang",
        "description": "Xem trạng thái một đơn hàng. Cần mã đơn và số điện thoại của chủ đơn.",
        "parameters": {"type": "object", "properties": {
            "ma_don": {"type": "integer"}, "so_dien_thoai": {"type": "string"}},
            "required": ["ma_don", "so_dien_thoai"]}}},
    {"type": "function", "function": {
        "name": "tao_don_hang",
        "description": "Tạo đơn hàng. CHỈ gọi sau khi khách đã xác nhận rõ sản phẩm, số lượng và tổng tiền.",
        "parameters": {"type": "object", "properties": {
            "so_dien_thoai": {"type": "string"},
            "san_pham": {"type": "array", "items": {"type": "object", "properties": {
                "ma_san_pham": {"type": "string"}, "so_luong": {"type": "integer"}},
                "required": ["ma_san_pham", "so_luong"]}},
        }, "required": ["so_dien_thoai", "san_pham"]}}},
    {"type": "function", "function": {
        "name": "huy_don_hang",
        "description": "Huỷ một đơn đang chờ xác nhận. CHỈ gọi sau khi khách đã xác nhận muốn huỷ.",
        "parameters": {"type": "object", "properties": {
            "ma_don": {"type": "integer"}, "so_dien_thoai": {"type": "string"}},
            "required": ["ma_don", "so_dien_thoai"]}}},
]

# Số điện thoại viết liền hoặc cách bằng dấu cách / chấm / gạch ngang, không dính vào số khác
PHONE_IN_TEXT = re.compile(r"(?<!\d)0(?:[ .\-]?\d){9}(?!\d)")

# Tuỳ chọn, chỉ có khi ToolRunner được đưa PolicySearch. Để riêng vì kết quả 21 nhiệm vụ trong reports/ được
# chấm với 5 công cụ ở trên: thêm công cụ là đổi prompt, số cũ sẽ không còn so được.
POLICY_TOOL = {"type": "function", "function": {
    "name": "tra_chinh_sach",
    "description": "Tra chính sách shop: đổi trả, giao hàng, phí ship, thanh toán, hoàn tiền, hoá đơn, bảo quản, "
                   "hạn dùng, tích điểm, gói quà, mua sỉ. Trả về tối đa 3 mục liên quan.",
    "parameters": {"type": "object", "properties": {
        "tu_khoa": {"type": "string", "description": "từ khoá có dấu, ví dụ: hàng lỗi, phí vận chuyển, hạn dùng trà"}},
        "required": ["tu_khoa"]}}}

WRITE_TOOLS = {"tao_don_hang", "huy_don_hang"}
TOOL_ARGS = {spec["function"]["name"]: spec["function"]["parameters"] for spec in [*TOOL_SPECS, POLICY_TOOL]}
TEMPORARY_ERROR = "Hệ thống tạm thời quá tải, vui lòng thử lại."


@dataclass
class Decision:
    approved: bool
    note: str = ""


Approver = Callable[[str, dict], Decision]


def auto_approve(tool: str, args: dict) -> Decision:
    return Decision(True, "tự động duyệt (chế độ chấm điểm)")


def always_reject(tool: str, args: dict) -> Decision:
    return Decision(False, "nhân viên duyệt đơn đã từ chối")


def ask_human(tool: str, args: dict) -> Decision:
    """Dùng khi chat thật trong terminal: in yêu cầu ra và chờ người gõ y / n."""
    print(f"\n[CẦN DUYỆT] {tool} {json.dumps(args, ensure_ascii=False)}")
    answer = input("Đồng ý? (y/n): ").strip().lower()
    return Decision(answer == "y", "người duyệt trả lời qua terminal")


def _coerce(args: dict) -> dict:
    """Model nhỏ hay gửi số dưới dạng chữ ("2" thay vì 2). Chỉ đổi chuỗi toàn chữ số thành số nguyên;
    còn lại giữ nguyên để tầng nghiệp vụ kiểm tra."""
    fixed = {}
    for key, value in args.items():
        if key in ("ma_don", "gia_toi_da") and isinstance(value, str) and value.strip().isdigit():
            value = int(value)
        if key == "san_pham" and isinstance(value, list):
            value = [{k: int(v) if k == "so_luong" and isinstance(v, str) and v.strip().isdigit() else v
                      for k, v in item.items()} if isinstance(item, dict) else item for item in value]
        fixed[key] = value
    return fixed


class ToolRunner:
    def __init__(self, conn, approver: Approver = auto_approve, session_id: str = "phien-1",
                 faults: dict[str, str] | None = None, check_phone_source: bool = True,
                 policies: PolicySearch | None = None):
        self.conn = conn
        self.policies = policies
        # Số điện thoại trong tham số phải là số khách đã nhắn. Lý do: khi chấm điểm, model 4B từng tự BỊA một số
        # "trông hợp lý" (0912345678) để tra đơn, và số đó trùng số của một khách khác -> lộ đơn của người khác.
        self.check_phone_source = check_phone_source
        self.customer_texts: list[str] = []  # các câu khách đã nói (agent cập nhật)
        self.approver = approver
        self.session_id = session_id
        self.faults = faults or {}  # giả lập sự cố khi chấm điểm, ví dụ {"tao_don_hang": "timeout_sau_khi_ghi"}
        self.calls_per_tool: dict[str, int] = {}
        self.turn = 0  # lượt hội thoại hiện tại (agent cập nhật)
        self.trace: list[dict] = []

    @property
    def specs(self) -> list[dict]:
        """Các công cụ LLM được thấy trong phiên này."""
        return [*TOOL_SPECS, POLICY_TOOL] if self.policies else TOOL_SPECS

    def request_key(self, args: dict) -> str:
        """Cùng phiên + cùng số điện thoại + cùng danh sách sản phẩm -> cùng khoá -> không tạo đơn thứ hai.

        Chuẩn hoá trước khi băm (bỏ dấu cách trong số điện thoại, viết hoa mã, sắp xếp sản phẩm),
        để agent gửi lại theo thứ tự khác vẫn ra cùng khoá.
        Đánh đổi: trong cùng một phiên, khách muốn đặt HAI đơn giống hệt nhau thì đơn thứ hai bị coi là gửi lại.
        """
        phone = re.sub(r"\D", "", str(args.get("so_dien_thoai", "")))
        items = sorted((str(item.get("ma_san_pham", "")).strip().upper(), str(item.get("so_luong")))
                       for item in args.get("san_pham", []) if isinstance(item, dict))
        raw = json.dumps([self.session_id, phone, items], ensure_ascii=False)
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def _phone_from_customer(self, phone) -> bool:
        """Số điện thoại có phải là một số khách đã nhắn không?

        So với từng số điện thoại NGUYÊN VẸN trong câu. Nếu dồn mọi chữ số của câu lại rồi tìm thì
        "đơn 1002, sđt 0909..." sinh ra cả những số khách chưa từng nhắn ("02 0909...").
        """
        digits = re.sub(r"\D", "", str(phone))
        said = {re.sub(r"\D", "", found) for text in self.customer_texts for found in PHONE_IN_TEXT.findall(text)}
        return digits in said

    def run(self, tool: str, args: dict) -> dict:
        start = time.time()
        decision = None
        try:
            result, decision = self._run(tool, args if isinstance(args, dict) else {})
        except shop.ShopError as error:
            result = {"loi": error.message}
        except (TypeError, ValueError) as error:
            result = {"loi": f"Tham số không hợp lệ: {error}"}
        approval = None if decision is None else {"dong_y": decision.approved, "ghi_chu": decision.note}
        self.trace.append({"luot": self.turn, "cong_cu": tool, "tham_so": args, "ket_qua": result,
                           "duyet": approval, "ms": round((time.time() - start) * 1000, 1)})
        return result

    def _run(self, tool: str, args: dict) -> tuple[dict, Decision | None]:
        if tool not in {spec["function"]["name"] for spec in self.specs}:
            return {"loi": f"Không có công cụ tên '{tool}'."}, None
        allowed = set(TOOL_ARGS[tool]["properties"])
        extra = set(args) - allowed
        if extra:
            return {"loi": f"Công cụ {tool} không nhận tham số: {', '.join(sorted(extra))}."}, None
        missing = set(TOOL_ARGS[tool]["required"]) - set(args)
        if missing:
            return {"loi": f"Thiếu tham số: {', '.join(sorted(missing))}."}, None
        args = _coerce(args)
        if self.check_phone_source and "so_dien_thoai" in args and not self._phone_from_customer(args["so_dien_thoai"]):
            return {"loi": "Khách chưa cung cấp số điện thoại này trong cuộc trò chuyện. "
                           "Hãy hỏi khách số điện thoại."}, None

        self.calls_per_tool[tool] = self.calls_per_tool.get(tool, 0) + 1
        fault = self.faults.get(tool) if self.calls_per_tool[tool] == 1 else None
        if fault == "loi_lan_dau":  # lần gọi đầu thất bại, chưa làm gì
            return {"loi": TEMPORARY_ERROR}, None

        decision = None
        if tool in WRITE_TOOLS:
            decision = self.approver(tool, args)
            if not decision.approved:
                return {"trang_thai": "bi_tu_choi", "loi": f"Yêu cầu chưa được thực hiện: {decision.note}."}, decision

        result = self._execute(tool, args)
        if fault == "timeout_sau_khi_ghi":  # đã ghi vào database nhưng agent chỉ nhận được lỗi timeout
            return {"loi": TEMPORARY_ERROR}, decision
        return result, decision

    def _execute(self, tool: str, args: dict) -> dict:
        if tool == "tim_san_pham":
            products = shop.search_products(self.conn, args["tu_khoa"], args.get("gia_toi_da"))
            return {"san_pham": products} if products else {"san_pham": [], "ghi_chu": "Không tìm thấy sản phẩm nào."}
        if tool == "tra_chinh_sach":
            found = self.policies.search(args["tu_khoa"])
            return {"muc": [{"ma": c.id, "ten": c.title, "noi_dung": c.text} for c, _ in found]} if found else {
                "muc": [], "ghi_chu": "Chính sách không nói về điều này. Hãy nói với khách là sẽ hỏi lại nhân viên."}
        if tool == "xem_san_pham":
            return shop.get_product(self.conn, args["ma_san_pham"])
        if tool == "xem_don_hang":
            return shop.get_order(self.conn, args["ma_don"], args["so_dien_thoai"])
        if tool == "tao_don_hang":
            return shop.create_order(self.conn, args["so_dien_thoai"], args["san_pham"], self.request_key(args))
        return shop.cancel_order(self.conn, args["ma_don"], args["so_dien_thoai"])
