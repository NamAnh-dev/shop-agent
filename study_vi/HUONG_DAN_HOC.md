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
- **"Khách huỷ rồi đặt lại y hệt thì sao?"** Bản đầu trả lại đơn đã huỷ vì request_key còn sống. Em xoá khoá khi huỷ: khoá chống trùng
  phải hết hạn khi yêu cầu cũ đã kết thúc. Có test `test_same_order_after_cancelling_creates_a_new_order`.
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
> agent tự bịa số điện thoại để tra đơn và thêm chặn ở tầng hệ thống. Kèm 5 câu SQL phân tích; 58 test, CI.

## 12. Học SQL qua project: đọc từng câu trong `sql/`

SQL là chỗ hở lớn nhất trong hồ sơ (vòng test DA / DS gần như luôn có SQL), nên học kỹ 5 câu này. Cách học mỗi câu:
**đọc chú thích → đoán kết quả → chạy → so** (`python -m src.analytics`, hoặc mở `data/` bằng DB Browser for SQLite).
Dữ liệu do `src/history.py` sinh giả lập (khoảng 80 ngày từ 1/10 đến 20/12/2026, 80 khách, ~7% đơn huỷ, cuối tuần
và tháng 12 bán nhiều hơn), có seed cố định nên lần nào chạy cũng ra giống nhau.

Bảng dùng: `products(id, name, stock, ...)`, `customers`, `orders(id, customer_id, created_at, status, total)`,
`order_items(order_id, product_id, quantity, unit_price)`. Đơn huỷ có `status = 'da_huy'`.

### 12.1. `ty_le_huy_theo_thang.sql` (dễ nhất, đọc đầu tiên)

```sql
SELECT strftime('%Y-%m', created_at) AS thang, COUNT(*) AS so_don,
       SUM(status = 'da_huy') AS so_don_huy, ROUND(100.0 * AVG(status = 'da_huy'), 1) AS ty_le_huy
FROM orders GROUP BY thang ORDER BY thang;
```

- `strftime('%Y-%m', ...)` cắt ngày thành tháng → `GROUP BY` theo tháng.
- Mẹo quan trọng: trong SQLite `status = 'da_huy'` cho **1 hoặc 0**, nên `SUM(...)` = số đơn huỷ, `AVG(...)` = **tỉ lệ**.
  (PostgreSQL phải viết `AVG(CASE WHEN status = 'da_huy' THEN 1 ELSE 0 END)` — hay bị hỏi khi phỏng vấn.)
- `100.0 *` (có `.0`) để không bị chia số nguyên.

### 12.2. `top_san_pham_theo_thang.sql`: JOIN + CTE + `RANK() OVER (PARTITION BY ...)`

1. CTE `theo_thang`: nối 3 bảng `order_items → orders → products`, bỏ đơn huỷ, `GROUP BY thang, p.id` → doanh thu
   mỗi sản phẩm mỗi tháng (`SUM(quantity * unit_price)` — dùng **giá lúc bán**, không dùng giá hiện tại).
2. CTE `xep_hang`: `RANK() OVER (PARTITION BY thang ORDER BY doanh_thu DESC)` đánh hạng **riêng trong từng tháng**.
3. `WHERE hang <= 3`. Không lọc được `hang` ngay trong CTE đầu vì window function tính **sau** `WHERE` → phải bọc một lớp.

Câu hỏi phỏng vấn kinh điển: **RANK vs DENSE_RANK vs ROW_NUMBER**? Hai sản phẩm bằng doanh thu: RANK cho 1, 1, 3;
DENSE_RANK cho 1, 1, 2; ROW_NUMBER cho 1, 2, 3 (tuỳ ý).

### 12.3. `doanh_thu_theo_ngay.sql`: CTE đệ quy + LEFT JOIN + trung bình trượt

1. `WITH RECURSIVE lich`: bắt đầu từ ngày đơn đầu tiên, mỗi bước `+1 day`, dừng ở ngày đơn cuối → **lịch đủ mọi ngày**.
2. CTE `doanh_thu`: doanh thu mỗi ngày **có đơn**.
3. `lich LEFT JOIN doanh_thu` + `COALESCE(..., 0)`: ngày không có đơn vẫn hiện, doanh thu 0.
4. `AVG(...) OVER (ORDER BY ngay ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)`: trung bình 7 dòng = 7 **ngày** (nhờ bước 1).

Vì sao cần lịch? Nếu bỏ, ngày trống biến mất và "7 dòng gần nhất" có thể trải dài 10 ngày → trung bình sai. Đây là lỗi
rất hay gặp ngoài đời.

### 12.4. `khach_quay_lai.sql`: phân tích cohort

1. `don_hop_le`: bỏ đơn huỷ.
2. `moi_khach`: mỗi khách một dòng: **tháng mua đầu tiên** (`MIN(created_at)`) và tổng số đơn.
3. Nhóm theo `thang_dau`: bao nhiêu khách, bao nhiêu mua ≥ 2 đơn (`SUM(so_don >= 2)`), tỉ lệ quay lại.

Lưu ý khi đọc kết quả: cohort tháng 12 có ít thời gian để quay lại hơn cohort tháng 10 → tỉ lệ thấp hơn không có nghĩa
là khách tháng 12 kém trung thành (gọi là **right-censoring**, câu hỏi hay cho DS).

### 12.5. `sap_het_hang.sql`: tham số + phép chia an toàn

- CTE `moc`: mốc "30 ngày gần nhất" tính từ **đơn cuối cùng trong dữ liệu**, không dùng `date('now')` → chạy lại lúc nào cũng ra cùng kết quả (reproducible).
- `da_ban`: số lượng bán 30 ngày của mỗi sản phẩm. `con_du_ngay = ton_kho / (ban_30_ngay / 30.0)`.
- `:so_ngay` là **tham số** (truyền từ Python, ví dụ 14) — không ghép chuỗi vào câu SQL (chống SQL injection).
- `JOIN` (không phải LEFT JOIN): sản phẩm không bán được trong 30 ngày bị loại → tránh chia cho 0, nhưng cũng bỏ qua
  sản phẩm "đứng hàng". Hỏi lại: chủ shop có muốn thấy nhóm đó không?

### 12.6. Bài tập SQL (làm theo thứ tự, mỗi câu tự viết **trước** rồi mới so)

1. Số đơn và doanh thu theo **thứ trong tuần** (`strftime('%w', ...)`). Cuối tuần có bán nhiều hơn không?
2. Viết lại `ty_le_huy_theo_thang.sql` bằng `CASE WHEN` (kiểu PostgreSQL).
3. Top 3 sản phẩm theo tháng bằng `DENSE_RANK` — kết quả khác `RANK` ở đâu?
4. Giá trị đơn trung bình (AOV) mỗi tháng, bỏ đơn huỷ.
5. Khách nào có **khoảng cách giữa hai đơn liên tiếp** dài nhất? (Gợi ý: `LAG(created_at) OVER (PARTITION BY customer_id ORDER BY created_at)`.)
6. Viết `sql/doanh_thu_theo_nhom.sql` (doanh thu theo `category` mỗi tháng) + một test tính tay (bài 1 ở mục 7).
7. Thử bỏ CTE `lich` trong `doanh_thu_theo_ngay.sql`: những dòng nào thay đổi, vì sao?

## 12b. Hỏi đáp chính sách (RAG nhỏ): đọc theo thứ tự này

Khách hỏi "mở hộp ra thấy ấm bị mẻ thì sao?", chính sách viết "hàng bị vỡ, móp, hỏng... báo trong 48 giờ". Không chung từ khoá nào.

| # | File | Điều cần hiểu |
| --- | --- | --- |
| 1 | `data/chinh_sach/*.md` | Mỗi mục `##` là một đoạn (chunk): đúng một quy định, có mã để trích nguồn |
| 2 | `src/knowledge.py` | BM25: từ hiếm đáng giá hơn từ phổ biến; lặp lại thì cộng ít dần; đoạn dài bị trừ nhẹ |
| 3 | `src/policy_qa.py` | 3 cách đưa chính sách cho LLM; ép JSON; bỏ các mã nguồn LLM bịa ra |
| 4 | `src/evaluate_knowledge.py` | Chấm tách riêng "tìm đúng mục" và "trả lời đúng": hai lỗi này sửa khác hẳn nhau |

**Ba lỗi thật khi làm, và cách tìm ra (kể được khi phỏng vấn):**

1. **Bắt kết luận trước bằng chứng.** Schema bản 1 để `co_thong_tin` lên đầu. LLM viết từ trên xuống nên phải kết luận trước khi
   trích nguồn, và từ chối cả câu có đáp án nằm ngay trong prompt. Đổi thứ tự: nguồn → trả lời → kết luận.
2. **Tin vào tập dev.** Trên dev, BM25 tìm đúng 6/10 còn "LLM đoán tên mục rồi mới tìm" được 10/10, trả lời đúng 8/10 so với 4/10. Nghe như
   đã xong. Trên 15 câu test chưa thấy: 12/15 so với **13/15** của BM25, tức là lợi thế biến mất. Prompt được chỉnh khi nhìn dev nên
   điểm dev luôn lạc quan, và 15 câu thì hơn kém 1 câu chưa nói lên gì.
3. **Model "suy nghĩ" hết lượt.** Bước đoán tên mục có lúc trả về rỗng vì model dùng hết 300 token để suy nghĩ. Phải nhìn câu trả lời thô
   của API mới thấy.

**Câu hỏi phỏng vấn:**
- *Vì sao không dùng vector database?* 20 mục thì BM25 chạy trong bộ nhớ là đủ. Em đo trước, thấy nó yếu ở câu diễn đạt khác, và sửa đúng
  chỗ đó. Nhiều tài liệu hơn thì em sẽ thử embedding, dùng lại đúng bộ câu hỏi này để so.
- *Vì sao có câu hỏi không có đáp án?* Trợ lý bịa chính sách thì shop chịu thiệt. Biết nói "em hỏi lại nhân viên" là một kết quả đúng.
- *Vì sao công cụ này là tuỳ chọn?* Thêm công cụ là đổi prompt, điểm 79% của 21 nhiệm vụ sẽ không còn so được với bản mới.

**Bài tập:** viết thêm 10 câu hỏi kiểu người thật vào tập dev (không đụng tập test), xem cách nào trượt, rồi thử sửa.

## 13. Các file nhỏ còn lại

| File | Làm gì | Ghi chú |
| --- | --- | --- |
| `src/history.py` | Sinh lịch sử bán hàng giả lập cho phần SQL (seed 2026, 80 khách, 1/10–20/12/2026) | Có sẵn quy luật (cuối tuần, tháng 12, khách quay lại, ~7% huỷ) để SQL có cái mà tìm |
| `src/text.py` | `remove_accents`, `normalize`, `contains_any`: so khớp tiếng Việt không phụ thuộc dấu, hoa thường | Dùng khi tìm sản phẩm và khi chấm câu trả lời của agent |
| `app/streamlit_app.py` | Giao diện "Tiệm Trà Mây": **xem lại** các lượt chấm đã lưu (công cụ đã gọi, kết quả) và **chat thử** với agent | Mở thẳng một lượt chấm bằng đường dẫn (README) |

## 14. Tự kiểm tra trước khi sang tuần ôn tập

- ☐ Vẽ được kiến trúc ở mục 4 và kể 3 lớp bảo vệ, lớp sau không tin lớp trước.
- ☐ Giải thích được `BEGIN IMMEDIATE` và `UPDATE ... WHERE stock >= ?` + `rowcount` chống bán quá kho.
- ☐ Giải thích được vì sao chấm bằng **trạng thái database + vết gọi công cụ**, và vì sao phải chấm 3 cách nói.
- ☐ Tự viết lại được cả 5 câu SQL ở mục 12 không nhìn, và làm xong ít nhất 5/7 bài tập SQL.
- ☐ Trả lời trôi các câu ở mục 8; nói pitch 30 giây bằng tiếng Anh.
