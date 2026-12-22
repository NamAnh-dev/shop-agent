"""Test cho phần hỏi đáp chính sách (src/knowledge.py, policy_qa.py, evaluate_knowledge.py). Không cần LLM thật."""

import pytest

from src.evaluate_knowledge import QUESTIONS_PATH, grade, read_jsonl
from src.knowledge import Chunk, PolicySearch, load_chunks, words
from src.policy_qa import answer


def test_every_section_becomes_one_chunk_with_a_unique_id():
    chunks = load_chunks()
    assert len(chunks) == 20 and len({c.id for c in chunks}) == 20
    first = next(c for c in chunks if c.id == "doi_tra#thoi-han-doi-tra")
    assert first.title == "Đổi trả: Thời hạn đổi trả" and "7 ngày" in first.text


def test_questions_point_to_real_sections():
    ids = {c.id for c in load_chunks()}
    questions = read_jsonl(QUESTIONS_PATH)
    assert len({q["id"] for q in questions}) == len(questions) == 33
    assert all(q["muc"] in ids for q in questions if q["muc"])
    assert all(bool(q["phai_co"]) == bool(q["muc"]) for q in questions)


def test_words_ignore_accents_and_add_syllable_pairs():
    assert words("Đổi trả hàng") == ["doi", "tra", "hang", "doi_tra", "tra_hang"]
    assert words("shop có không") == []            # toàn từ không mang nghĩa để tìm


def test_rare_word_beats_common_word():
    chunks = [Chunk("a", "A", "giao hàng nhanh"), Chunk("b", "B", "giao hàng chậm"), Chunk("c", "C", "giao hoả tốc")]
    assert PolicySearch(chunks).search("giao hoa toc")[0][0].id == "c"
    assert PolicySearch(chunks).search("xyz") == []


def test_question_without_accents_finds_the_same_section():
    search = PolicySearch()
    with_accents = search.search("Thời hạn đổi trả")[0][0].id
    assert with_accents == search.search("thoi han doi tra")[0][0].id == "doi_tra#thoi-han-doi-tra"


def test_no_section_found_means_no_llm_call():
    def must_not_be_called(prompt, schema):
        raise AssertionError("Không tìm thấy mục nào thì không được gọi LLM")
    result = answer("xyz", "bm25", PolicySearch(), ask=must_not_be_called)
    assert not result["co_thong_tin"] and result["nguon"] == []


def test_invented_sources_are_removed():
    def fake(prompt, schema):
        return {"co_thong_tin": True, "tra_loi": "7 ngày", "nguon": ["[doi_tra#thoi-han-doi-tra]", "bia_dat#muc"]}
    assert answer("Thời hạn đổi trả", "bm25", PolicySearch(), ask=fake)["nguon"] == ["doi_tra#thoi-han-doi-tra"]


def test_rewritten_question_keeps_the_original_words():
    prompts = []

    def fake(prompt, schema):
        prompts.append(prompt)
        if "tu_khoa" in schema["properties"]:
            return {"tu_khoa": "hàng lỗi giao sai"}
        return {"co_thong_tin": True, "tra_loi": "báo trong 48 giờ", "nguon": []}
    result = answer("Mở hộp thấy ấm bị mẻ, bánh pía thì sao", "viet_lai", PolicySearch(), ask=fake)
    assert "doi_tra#hang-loi-hoac-giao-sai" in result["tim_thay"]       # nhờ từ khoá viết lại
    assert "bao_quan#bao-quan-banh-pia" in result["tim_thay"]           # nhờ câu gốc


@pytest.mark.parametrize("reply, known, expected", [
    ("Trong 7 ngày ạ", True, True), ("Trong 10 ngày ạ", True, False), ("Trong 7 ngày ạ", False, False)])
def test_grade_answerable_question(reply, known, expected):
    question = {"muc": "a", "phai_co": [["7 ngày"]]}
    result = {"co_thong_tin": known, "tra_loi": reply, "nguon": ["a"], "tim_thay": ["a"]}
    assert grade(question, result) == {"tim_dung": True, "dung": expected, "nguon_dung": True}


def test_grade_question_without_answer_requires_refusal():
    question = {"muc": None, "phai_co": []}
    assert grade(question, {"co_thong_tin": False, "tra_loi": "..."})["dung"]
    assert not grade(question, {"co_thong_tin": True, "tra_loi": "Có ạ"})["dung"]


def test_search_quality_does_not_get_worse():
    """Cổng chặn: sửa cách tách từ hay sửa văn bản chính sách mà tìm kém đi thì CI đỏ, không cần gọi LLM.

    Mức 6/10 là kết quả BM25 hiện tại trên tập dev. Làm tốt hơn thì nâng con số này lên.
    """
    search = PolicySearch()
    dev = [q for q in read_jsonl(QUESTIONS_PATH) if q["tap"] == "dev" and q["muc"]]
    found = sum(q["muc"] in [c.id for c, _ in search.search(q["cau_hoi"])] for q in dev)
    assert found >= 6, f"BM25 chỉ còn tìm đúng {found}/{len(dev)} câu dev"
