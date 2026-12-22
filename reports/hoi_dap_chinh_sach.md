# Hỏi đáp chính sách shop

File này do `python -m src.evaluate_knowledge` tự sinh ra. Đừng sửa tay.

Model: Qwen3 4B (instruct) chạy bằng Ollama trên CPU, temperature 0. 20 mục chính sách.

## Tập test (15 câu có đáp án, 5 câu không có)

| Cách                               | Tìm đúng mục   | Trả lời đúng   | Trích đúng nguồn   | Từ chối đúng câu không có   | Giây / câu (trung vị)   |
|:-----------------------------------|:---------------|:---------------|:-------------------|:----------------------------|:------------------------|
| Nhét hết 20 mục vào prompt         | –              | 12/15          | 12/15              | 5/5                         | 19                      |
| BM25, top 3                        | 14/15          | 13/15          | 13/15              | 4/5                         | 16                      |
| LLM viết lại câu hỏi + BM25, top 3 | 14/15          | 12/15          | 12/15              | 5/5                         | 20                      |

## Trả lời đúng theo cách khách hỏi (test)

|                     | Nhét hết 20 mục vào prompt   | BM25, top 3   | LLM viết lại câu hỏi + BM25, top 3   |
|:--------------------|:-----------------------------|:--------------|:-------------------------------------|
| Đúng chuẩn          | 5/5                          | 5/5           | 5/5                                  |
| Diễn đạt khác       | 4/5                          | 3/5           | 3/5                                  |
| Không dấu, viết tắt | 3/5                          | 5/5           | 4/5                                  |

## Tập dev (10 câu có đáp án, 3 câu không có; đã nhìn khi chỉnh)

| Cách                               | Tìm đúng mục   | Trả lời đúng   | Trích đúng nguồn   | Từ chối đúng câu không có   | Giây / câu (trung vị)   |
|:-----------------------------------|:---------------|:---------------|:-------------------|:----------------------------|:------------------------|
| Nhét hết 20 mục vào prompt         | –              | 7/10           | 7/10               | 3/3                         | 14                      |
| BM25, top 3                        | 6/10           | 4/10           | 5/10               | 3/3                         | 9                       |
| LLM viết lại câu hỏi + BM25, top 3 | 10/10          | 8/10           | 8/10               | 3/3                         | 18                      |

## Các câu sai trên test

- **Nhét hết 20 mục vào prompt** · "noi thanh ha noi may ngay co hang" → Có, giao hoả tốc trong 2 giờ chỉ có ở nội thành Hà Nội, phí 50.000đ, nhận đơn trước 17 giờ. (cần: `giao_hang#thoi-gian-giao`)
- **Nhét hết 20 mục vào prompt** · "cho tra vao tu lanh dc ko" → Shop sẽ hỏi lại nhân viên. (cần: `bao_quan#cach-cat-tra`)
- **Nhét hết 20 mục vào prompt** · "Lỡ bóc trà sen ra ngửi rồi, giờ trả lại được không?" → Shop sẽ hỏi lại nhân viên. (cần: `doi_tra#san-pham-khong-nhan-doi-tra`)
- **BM25, top 3** · "Lỡ bóc trà sen ra ngửi rồi, giờ trả lại được không?" → Shop sẽ hỏi lại nhân viên. (cần: `doi_tra#san-pham-khong-nhan-doi-tra`)
- **BM25, top 3** · "Công ty mình muốn lấy 50 gói làm quà Tết, giá thế nào?" → Công ty bạn muốn lấy 50 gói làm quà Tết, shop sẽ hỗ trợ gói quà miễn phí cho đơn từ 300.000đ. Vì vậy, giá cho 50 gói là 0đ. (cần: `khach_than_thiet#mua-si`)
- **BM25, top 3** · "mua tra gop duoc khong shop" → Khách thân thiết có thể mua sỉ. Mua từ 20 sản phẩm cùng loại thì liên hệ hotline để nhận báo giá sỉ. Trợ lý không tự báo giá sỉ. (cần: `từ chối`)
- **LLM viết lại câu hỏi + BM25, top 3** · "cho tra vao tu lanh dc ko" → Shop sẽ hỏi lại nhân viên. (cần: `bao_quan#cach-cat-tra`)
- **LLM viết lại câu hỏi + BM25, top 3** · "Lỡ bóc trà sen ra ngửi rồi, giờ trả lại được không?" → Shop sẽ hỏi lại nhân viên. (cần: `doi_tra#san-pham-khong-nhan-doi-tra`)
- **LLM viết lại câu hỏi + BM25, top 3** · "Công ty mình muốn lấy 50 gói làm quà Tết, giá thế nào?" → Công ty bạn muốn lấy 50 gói làm quà Tết. Theo chính sách, gói quà miễn phí cho đơn từ 300.000đ. Vì vậy, với 50 gói, tổng giá trị đơn hàng sẽ được miễn phí gói quà. Tuy nh (cần: `khach_than_thiet#mua-si`)
