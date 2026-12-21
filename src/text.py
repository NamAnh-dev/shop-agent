"""Xử lý chữ tiếng Việt dùng chung."""

import re
import unicodedata


def remove_accents(text: str) -> str:
    """Bỏ dấu: "Trà ô long" -> "Tra o long". Dùng để tìm kiếm và chấm điểm không phụ thuộc dấu."""
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn"))


def normalize(text: str) -> str:
    """Chữ thường, bỏ dấu, gộp khoảng trắng: để so khớp câu trả lời của agent."""
    return re.sub(r"\s+", " ", remove_accents(text).lower()).strip()


def contains_any(text: str, phrases: list[str]) -> bool:
    """Câu `text` có chứa ít nhất một cụm trong `phrases` không (không phân biệt hoa thường, dấu)?"""
    plain = normalize(text)
    return any(normalize(phrase) in plain for phrase in phrases)


def money_mentions(text: str) -> set[int]:
    """Các số tiền xuất hiện trong câu: "205.000đ", "205,000", "205000", "205k" -> {205000}."""
    amounts = set()
    for number, k in re.findall(r"(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(k\b)?", text.lower()):
        value = int(re.sub(r"[.,]", "", number))
        amounts.add(value * 1000 if k else value)
    return amounts
