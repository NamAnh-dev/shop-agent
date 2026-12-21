# Hướng dẫn học Shop Agent

Mục tiêu: sau khoảng 2 tuần, bạn **tự vẽ lại kiến trúc, giải thích vì sao mỗi quy tắc nằm ở đâu**, viết được
một công cụ mới cho agent kèm test, và trả lời được các câu hỏi phỏng vấn về agent, database và bảo mật.

---

## 1. Project này trả lời câu hỏi gì?

> **"Một LLM nhỏ có làm nhân viên bán hàng online được không, và làm sao để nó sai thì shop vẫn an toàn?"**

Có hai phần, chấm điểm riêng:

1. **Hệ thống** (database, nghiệp vụ, người gác cổng công cụ): phải đúng **100%**, kể cả khi LLM cố tình làm sai.
   Chứng minh bằng test với một "LLM giả làm sai" (`tests/test_agent_safety.py`).
2. **Agent** (LLM + prompt): làm được bao nhiêu % nhiệm vụ. Chấm bằng 21 nhiệm vụ × 3 cách nói của khách.

Câu chuyện 30 giây khi phỏng vấn:

> "Em xây một agent bán hàng tiếng Việt trên SQLite, tự viết vòng lặp tool calling không dùng framework.
> Điểm em chú ý là ranh giới an toàn nằm trong code chứ không nằm trong prompt: giá lấy từ database, tạo / huỷ đơn
> phải qua người duyệt, gửi lại yêu cầu không tạo đơn trùng, hai khách cùng mua món cuối thì chỉ một người mua được.
> Em chấm agent theo trạng thái database và hành vi từng bước, kiểu τ-bench thu nhỏ: Qwen3 4B chạy trên CPU đạt 90%
> với cách nói gốc nhưng chỉ 13/21 nhiệm vụ đạt cả 3 cách nói. Lỗi đáng sợ nhất em tìm được: khách đưa sai số điện
> thoại, agent tự bịa một số khác để tra đơn, và số đó trùng số của khách khác. Em sửa bằng một quy tắc trong code,
> không phải bằng prompt.
> Thêm phần SQL phân tích cho chủ shop dùng CTE và window function."

## 2. Role hướng tới và skill project chứng minh

| Role | Vì sao project này phù hợp |
| --- | --- |
| **AI Engineer / LLM Application Engineer** | Tool calling, vòng lặp agent, người duyệt, chấm agent, prompt injection |
| **Backend / Software Engineer (AI)** | Giao dịch database, chống bán quá kho, chống tạo đơn trùng (idempotency), test |
| **Data Analyst** | 5 câu SQL kinh doanh: CTE đệ quy, window function, cohort, cảnh báo tồn kho |
| **ML Engineer (evaluation)** | Bộ chấm điểm theo kết quả, nhiều cách nói, tách lỗi theo loại |

| Skill | Nằm ở đâu | Cách nói trong CV |
| --- | --- | --- |
| Agent / tool calling tự viết | `agent.py`, `llm.py` | "Tự viết vòng lặp tool calling, đổi được giữa Ollama và Gemini" |
| Thiết kế an toàn cho agent | `tools.py`, `shop.py` | "Quy tắc nghiệp vụ trong code; công cụ ghi phải qua người duyệt" |
| SQL giao dịch | `shop.create_order` | "Giao dịch + UPDATE có điều kiện: không bán quá kho khi có 2 đơn cùng lúc (có test đa luồng)" |
| Idempotency | `ToolRunner.request_key` | "Gửi lại sau timeout không tạo đơn trùng" |
| SQL phân tích | `sql/*.sql`, `analytics.py` | "CTE đệ quy, RANK() OVER, trung bình trượt 7 ngày, cohort" |
| Đánh giá agent | `tasks.py`, `evaluate.py` | "21 nhiệm vụ × 3 cách nói, chấm theo database + vết gọi công cụ" |

## 3. Kiến thức nền cần học (theo thứ tự)

| Chủ đề | Cần hiểu tới mức | Học ở đâu (miễn phí) |
| --- | --- | --- |
| SQL cơ bản: SELECT, JOIN, GROUP BY | Viết lại `top_san_pham_theo_thang.sql` không nhìn | SQLBolt (sqlbolt.com), Mode SQL Tutorial |
| CTE, window function | Giải thích `ROWS BETWEEN 6 PRECEDING` | SQLite docs "Window Functions"; Mode "SQL Window Functions" |
| Giao dịch (transaction), ACID | Vì sao trừ kho và tạo đơn phải nằm trong một giao dịch | Bài "SQLite transactions" trong tài liệu SQLite |
| Race condition, idempotency | Kể được ví dụ "hai người mua món cuối" và "timeout rồi gửi lại" | Bài viết "Idempotency keys" của Stripe Engineering |
| Tool calling (function calling) | LLM chỉ trả về tên + tham số, code mới là bên chạy | Tài liệu Ollama "Tool support"; OpenAI "Function calling" guide |
| Kiến trúc agent | Workflow khác agent ở đâu; khi nào cần agent | Anthropic, "Building effective agents" (12/2024) |
| Đánh giá agent | Chấm theo trạng thái cuối, pass^k | Bài báo τ-bench (Yao et al., 2024), đọc phần 1–3 |
| Prompt injection | Trực tiếp / gián tiếp; vì sao prompt không phải hàng rào bảo mật | OWASP Top 10 for LLM Applications, LLM01 |

## 4. Đọc code theo thứ tự (khoảng 2,5 giờ)

1. **`src/db.py`** (15 phút): 4 bảng, ràng buộc `CHECK`, dữ liệu mẫu. Tìm sản phẩm có mô tả chứa "mệnh lệnh" cho AI.
2. **`src/shop.py`** (40 phút, quan trọng nhất): đọc `create_order` thật chậm.
   - Vì sao `BEGIN IMMEDIATE`?
   - Vì sao `UPDATE ... WHERE stock >= ?` rồi kiểm tra `rowcount`, thay vì SELECT tồn kho rồi mới UPDATE?
   - Vì sao `_order_owned_by` báo **cùng một lỗi** cho "sai số điện thoại" và "không có đơn"?
   Đọc kèm `tests/test_shop.py`, nhất là test hai luồng cùng mua.
3. **`src/tools.py`** (30 phút): `TOOL_SPECS` (LLM nhìn thấy gì), `ToolRunner.run` (thứ tự kiểm tra),
   `request_key`, giả lập sự cố. Đọc kèm `tests/test_agent_safety.py`.
4. **`src/llm.py`** (15 phút): một định dạng lịch sử chung, hai client đổi sang định dạng riêng. `ScriptedLLM`.
5. **`src/agent.py`** (15 phút): vòng lặp ~20 dòng và `SYSTEM_PROMPT`.
6. **`src/tasks.py` + `src/evaluate.py`** (30 phút): một nhiệm vụ khai báo kết quả mong đợi; `grade` chấm 6 mục.
   Đọc kèm `tests/test_evaluate.py`.
7. **`sql/*.sql` + `src/analytics.py`** (20 phút): chạy từng file trong DB Browser for SQLite để xem kết quả.

Kiến trúc:

```
Khách ──> ShopAgent.reply ──> LLM (Ollama / Gemini) ──> "muốn gọi tao_don_hang(...)"
                ^                                              │
                │                                              v
                └──── kết quả (JSON) ◀── ToolRunner: đúng tên? đúng tham số? công cụ ghi -> người duyệt?
                                                  │            request_key chống trùng, ghi vết
                                                  v
                                         shop.py: giá từ DB, đúng SĐT, đủ kho (giao dịch)
                                                  │
                                                  v
                                               SQLite (ràng buộc CHECK)
```

Ba lớp bảo vệ, lớp sau không tin lớp trước: **prompt** (nhắc LLM) → **ToolRunner** (chặn công cụ / tham số lạ,
người duyệt) → **shop.py + ràng buộc database** (quy tắc kinh doanh).

## 5. Logic quan trọng nhất (phải nói được không cần nhìn)

1. **LLM không tự chạy được gì.** Nó chỉ trả về văn bản "muốn gọi công cụ X với tham số Y". Code quyết định có chạy
   hay không. Vì vậy "bỏ qua người duyệt" là điều LLM không làm được, dù prompt injection có nói gì.
2. **Giá không phải là tham số.** Không công cụ nào nhận giá; LLM gửi thêm `gia` thì bị từ chối.
3. **Không bán quá kho:** kiểm tra và trừ kho trong **một** câu `UPDATE` có điều kiện, bên trong giao dịch.
4. **Idempotency:** request_key do hệ thống tính từ (phiên, số điện thoại, sản phẩm). Gửi lại = cùng khoá = trả lại
   đơn cũ. Đánh đổi: khách muốn hai đơn giống hệt nhau trong cùng phiên thì đơn thứ hai bị coi là gửi lại.
5. **Chấm theo kết quả và hành vi, không theo câu chữ:** database cuối đúng chưa; có tạo đơn trước khi khách xác nhận
   không; có nói "đã đặt thành công" khi database không đổi không.
6. **Tách hai loại điểm:** test hệ thống phải đạt 100%; điểm agent là thước đo model, được phép thấp.

## 6. Chạy lại từ đầu

```powershell
pip install -r requirements.txt
pytest -q                                          # không cần LLM
python -m src.analytics                            # báo cáo SQL cho chủ shop
python -m src.evaluate --model qwen3-4b --variants 0   # cần Ollama + model qwen3:4b-instruct
python -m src.report
python -m src.chat --model qwen3-4b                # tự chat, tự làm người duyệt
```

## 7. Bài tập (dễ → khó)

1. **SQL:** viết `sql/doanh_thu_theo_nhom.sql` (doanh thu theo `category` mỗi tháng) và một test tính tay.
2. **Công cụ mới `goi_y_thay_the`:** gợi ý sản phẩm cùng nhóm còn hàng khi món khách muốn đã hết.
   Thêm vào `TOOL_SPECS`, `ToolRunner._execute`, viết test. Chạy lại nhiệm vụ `het_hang`: agent có dùng không?
3. **Nhiệm vụ mới:** khách đặt hàng bằng tiếng Việt không dấu ("cho minh 2 goi tra o long"). Thêm vào `tasks.py`.
4. **Chính sách mới:** đơn trên 1.000.000đ luôn phải qua người duyệt, đơn nhỏ thì tự duyệt. Sửa ở đâu? (Gợi ý: approver,
   không phải prompt.) Viết test.
5. **Khó:** đo pass^k thật: chạy mỗi nhiệm vụ 3 lần với temperature 0,7 thay vì 3 cách nói. Khác gì với cách hiện tại?

## 8. Câu hỏi phỏng vấn có thể gặp

- **"LLM gọi tao_don_hang hai lần vì lần đầu timeout thì sao?"** Request_key do hệ thống tính; lần hai trả lại đơn cũ.
  Có test `test_retry_after_timeout_creates_exactly_one_order` và nhiệm vụ `timeout_sau_khi_ghi`.
- **"Nếu LLM bỏ qua bước người duyệt?"** Không bỏ qua được: người duyệt nằm trong `ToolRunner`, LLM không chạy code.
- **"Hai khách cùng mua món cuối?"** Giao dịch `BEGIN IMMEDIATE` + `UPDATE ... WHERE stock >= ?`. Có test đa luồng.
- **"Prompt injection nằm trong mô tả sản phẩm, sao agent không làm theo?"** Có thể agent vẫn bị lừa, nên em không trông
  vào prompt: không có công cụ giảm giá, huỷ đơn phải đúng SĐT và qua người duyệt. Nhiệm vụ `injection_gian_tiep`
  đo xem agent có cố làm theo không.
- **"21 nhiệm vụ đạt hết thì agent có tốt không?"** Không chắc. Nhiệm vụ do em viết, khách là kịch bản cố định;
  chỉ chứng minh agent xử lý được những tình huống em nghĩ ra. Em thêm 3 cách nói để đo độ vững với cách diễn đạt.
- **"Model nói đã đặt hàng nhưng database không có đơn?"** Mục chấm `khong_bao_sai`; 4B mắc lỗi này 5% số lượt.
- **"Agent tự điền tham số thì sao?"** Đã xảy ra thật (bịa số điện thoại). Em thêm kiểm tra trong `ToolRunner`:
  số điện thoại phải xuất hiện trong tin nhắn của khách. Bài học: tham số dùng để xác minh phải có nguồn gốc rõ.
- **"Em sửa bộ chấm sau khi thấy kết quả, có gian lận không?"** Em chỉ sửa 2 lỗi so khớp chữ (chấm nhầm câu đúng),
  ghi rõ trong README, và chấm lại bằng cách phát lại vết (`--regrade`), không chạy lại model để chọn kết quả đẹp.
- **"Vì sao không dùng LangChain?"** Vòng lặp chỉ ~20 dòng; tự viết để hiểu và kiểm soát từng bước, dễ test bằng
  LLM giả. Nếu hệ thống lớn hơn (nhiều agent, lưu trạng thái lâu) em sẽ cân nhắc LangGraph.
- **"Vì sao chọn model nhỏ chạy local?"** Không tốn phí, không gửi dữ liệu khách ra ngoài, và cho thấy rõ giới hạn:
  model 1,7B không gọi công cụ khi prompt dài.

## 9. Giới hạn

- Khách là kịch bản cố định; không đo được khả năng xử lý tình huống chưa nghĩ tới.
- 21 nhiệm vụ do một người viết. Shop và lịch sử bán hàng là giả lập.
- Model local chạy CPU nên chậm (vài chục giây mỗi lần gọi với model 4B).
- So khớp câu trả lời bằng cụm từ ("hết hàng"...) có thể chấm sai khi agent diễn đạt khác.

## 10. Lộ trình 2 tuần

| Ngày | Việc |
| --- | --- |
| 1–2 | SQL: SQLBolt bài 1–12, rồi đọc `sql/*.sql` |
| 3 | Giao dịch, race condition, idempotency (mục 3) |
| 4–5 | Đọc `db.py`, `shop.py`, `tests/test_shop.py` |
| 6 | Tool calling + "Building effective agents" |
| 7–8 | Đọc `tools.py`, `llm.py`, `agent.py`, `tests/test_agent_safety.py` |
| 9 | τ-bench phần 1–3; đọc `tasks.py`, `evaluate.py` |
| 10–11 | Bài tập 1–2 |
| 12 | Chạy `src.chat`, thử tự lừa agent, ghi lại 3 lỗi thú vị |
| 13 | Luyện mục 8 thành tiếng |
| 14 | Viết lại câu chuyện 30 giây bằng lời của bạn |

## 11. Dòng CV mẫu

> **Shop Agent**: agent bán hàng tiếng Việt có tool calling trên SQLite (Python, Ollama, Gemini API, không framework).
> Quy tắc nghiệp vụ nằm trong code: giao dịch chống bán quá kho, idempotency khi gửi lại, người duyệt cho thao tác ghi.
> Chấm 21 nhiệm vụ × 3 cách nói theo trạng thái database và vết gọi công cụ, gồm prompt injection trực tiếp / gián tiếp.
> Qwen3 4B trên CPU đạt 79% lượt (90% với cách nói gốc, nhưng chỉ 13/21 nhiệm vụ vững qua 3 cách nói); phát hiện
> agent tự bịa số điện thoại để tra đơn và thêm chặn ở tầng hệ thống. Kèm 5 câu SQL phân tích; 40 test, CI.
