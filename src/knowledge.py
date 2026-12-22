"""Tìm đoạn chính sách liên quan tới câu hỏi của khách (phần "R" trong RAG).

Vì sao không nhét cả 5 file chính sách vào prompt? Với 20 mục thì vẫn nhét được, nhưng model 4B chạy trên CPU chậm
theo độ dài prompt, và khi shop có 200 mục thì không nhét nổi. Tìm trước rồi chỉ đưa 3 mục liên quan nhất.

Vì sao dùng BM25 (đếm từ, có trọng số) mà không dùng embedding? Chính sách ngắn, từ khoá rõ, không phải tải thêm model.
Cách này được ĐO trong src/evaluate_knowledge.py: nó yếu ở đâu thì ghi ra, đó mới là lý do để thêm embedding.

Mỗi mục "## ..." trong data/chinh_sach/*.md là một đoạn (chunk): đúng một quy định, có mã riêng để trích nguồn.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from src.text import normalize

POLICY_DIR = Path(__file__).resolve().parents[1] / "data" / "chinh_sach"
K1, B = 1.5, 0.75       # hai hằng số chuẩn của BM25

# Từ xuất hiện trong hầu hết câu hỏi, không giúp tìm đúng mục (đã bỏ dấu)
STOP_WORDS = set(normalize(
    "shop có không ko được dc là thì và cho của mình em anh chị ạ vậy thế nào bao nhiêu lâu ra rồi "
    "khi nếu trong một các những với ở đi đến từ này đó").split())


@dataclass(frozen=True)
class Chunk:
    id: str          # "doi_tra#thoi-han-doi-tra"
    title: str       # "Đổi trả: Thời hạn đổi trả"
    text: str


def load_chunks(folder: Path = POLICY_DIR) -> list[Chunk]:
    """Cắt mỗi file theo tiêu đề "## "."""
    chunks = []
    for path in sorted(Path(folder).glob("*.md")):
        head, *sections = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        topic = head.strip().removeprefix("# ").strip()
        for section in sections:
            name, _, body = section.partition("\n")
            slug = normalize(name).replace(" ", "-")
            chunks.append(Chunk(f"{path.stem}#{slug}", f"{topic}: {name.strip()}", " ".join(body.split())))
    return chunks


def words(text: str, strip_accents: bool = True, bigrams: bool = True) -> list[str]:
    """Tách từ. Tiếng Việt viết rời từng âm tiết ("đổi trả"), nên thêm cả cặp âm tiết liền nhau ("doi_tra")."""
    text = normalize(text) if strip_accents else text.lower()
    singles = re.findall(r"\w+", text)
    result = [w for w in singles if normalize(w) not in STOP_WORDS]
    if bigrams:
        result += [f"{a}_{b}" for a, b in zip(singles, singles[1:], strict=False)
                   if not {normalize(a), normalize(b)} <= STOP_WORDS]
    return result


class PolicySearch:
    """BM25: từ hiếm đáng giá hơn từ phổ biến; lặp lại nhiều lần thì cộng thêm ít dần; đoạn dài bị trừ nhẹ."""

    def __init__(self, chunks: list[Chunk] | None = None, strip_accents: bool = True, bigrams: bool = True):
        self.chunks = load_chunks() if chunks is None else chunks
        self.options = {"strip_accents": strip_accents, "bigrams": bigrams}
        self.counts = [Counter(words(f"{c.title} {c.text}", **self.options)) for c in self.chunks]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average_length = sum(self.lengths) / len(self.lengths)
        seen_in = Counter(word for count in self.counts for word in count)      # từ này có trong mấy đoạn
        n = len(self.chunks)
        self.idf = {word: math.log(1 + (n - k + 0.5) / (k + 0.5)) for word, k in seen_in.items()}

    def search(self, question: str, k: int = 3) -> list[tuple[Chunk, float]]:
        """Tối đa k đoạn có điểm > 0, điểm cao trước."""
        query = set(words(question, **self.options))
        scored = []
        for chunk, count, length in zip(self.chunks, self.counts, self.lengths, strict=True):
            penalty = K1 * (1 - B + B * length / self.average_length)
            score = sum(self.idf[w] * count[w] * (K1 + 1) / (count[w] + penalty) for w in query if w in count)
            if score > 0:
                scored.append((chunk, score))
        return sorted(scored, key=lambda pair: -pair[1])[:k]
