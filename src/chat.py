"""Chat thử với agent ngay trong terminal. Mỗi lần agent muốn tạo / huỷ đơn, BẠN là người duyệt (gõ y / n).

Chạy:  python -m src.chat --model qwen3-4b
Gõ "vet" để xem các công cụ agent đã gọi, "thoat" để thoát.
"""

import argparse
import json
import sys

from src.agent import ShopAgent
from src.db import create_shop
from src.evaluate import MODELS
from src.knowledge import PolicySearch
from src.tools import ToolRunner, ask_human


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Chat với Shop Agent")
    parser.add_argument("--model", default="qwen3-4b", choices=list(MODELS))
    args = parser.parse_args()

    tools = ToolRunner(create_shop(), approver=ask_human, session_id="chat", policies=PolicySearch())
    agent = ShopAgent(MODELS[args.model](), tools)
    print("Tiệm Trà Mây xin chào! (gõ 'vet' để xem vết gọi công cụ, 'thoat' để thoát)")
    while True:
        text = input("\nBạn: ").strip()
        if text == "thoat":
            break
        if text == "vet":
            for call in tools.trace:
                print(json.dumps(call, ensure_ascii=False))
            continue
        print(f"Agent: {agent.reply(text)}")


if __name__ == "__main__":
    main()
