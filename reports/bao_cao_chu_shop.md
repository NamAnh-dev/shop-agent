# Báo cáo cho chủ shop (dữ liệu giả lập)

273 đơn từ 01/10 đến 20/12/2026, sinh bởi `src/history.py` (seed cố định). Mỗi bảng dưới đây là kết quả của một file trong `sql/`.

![Doanh thu](doanh_thu.png)

## Doanh thu mỗi ngày và trung bình 7 ngày (gộp theo tuần cho gọn; biểu đồ là theo ngày)
`sql/doanh_thu_theo_ngay.sql`

| tuan                  |   so_don |   doanh_thu |
|:----------------------|---------:|------------:|
| 2026-09-28/2026-10-04 |       20 |     5375000 |
| 2026-10-05/2026-10-11 |       19 |     5395000 |
| 2026-10-12/2026-10-18 |       19 |     6290000 |
| 2026-10-19/2026-10-25 |       17 |     5445000 |
| 2026-10-26/2026-11-01 |       15 |     6685000 |
| 2026-11-02/2026-11-08 |       16 |     4835000 |
| 2026-11-09/2026-11-15 |       17 |     3440000 |
| 2026-11-16/2026-11-22 |       19 |     4220000 |
| 2026-11-23/2026-11-29 |       17 |     3615000 |
| 2026-11-30/2026-12-06 |       28 |     7615000 |
| 2026-12-07/2026-12-13 |       31 |     8825000 |
| 2026-12-14/2026-12-20 |       26 |     7395000 |

*Lưu ý:* Ngày không có đơn được tính là 0 (nhờ bảng lịch), nên trung bình 7 ngày đúng là 7 ngày.

## Top 3 sản phẩm theo doanh thu mỗi tháng
`sql/top_san_pham_theo_thang.sql`

| thang   |   hang | san_pham                               |   so_luong |   doanh_thu |
|:--------|-------:|:---------------------------------------|-----------:|------------:|
| 2026-10 |      1 | Cà phê phin Robusta Buôn Ma Thuột 500g |         44 |     5280000 |
| 2026-10 |      2 | Bộ ấm chén gốm Bát Tràng               |         10 |     4500000 |
| 2026-10 |      3 | Cà phê Arabica Cầu Đất 250g            |         23 |     3335000 |
| 2026-11 |      1 | Trà ô long Bảo Lộc 100g                |         33 |     2805000 |
| 2026-11 |      2 | Cà phê phin Robusta Buôn Ma Thuột 500g |         21 |     2520000 |
| 2026-11 |      3 | Bình giữ nhiệt Mây 500ml               |         11 |     2420000 |
| 2026-12 |      1 | Cà phê phin Robusta Buôn Ma Thuột 500g |         39 |     4680000 |
| 2026-12 |      2 | Bộ ấm chén gốm Bát Tràng               |          7 |     3150000 |
| 2026-12 |      3 | Trà shan tuyết cổ thụ 100g             |         12 |     2160000 |

*Lưu ý:* Bộ ấm chén bán ít cái nhưng giá cao nên vẫn vào top doanh thu: xếp theo số lượng sẽ ra thứ tự khác.

## Sản phẩm sắp hết hàng (còn đủ bán dưới 14 ngày)
`sql/sap_het_hang.sql`

| ma    | san_pham                       |   ton_kho |   ban_30_ngay |   con_du_ngay |
|:------|:-------------------------------|----------:|--------------:|--------------:|
| CAF03 | Cà phê muối hoà tan hộp 10 gói |         0 |            19 |           0   |
| TRA04 | Trà shan tuyết cổ thụ 100g     |         0 |            14 |           0   |
| TRA03 | Trà sen Tây Hồ 50g             |         1 |             7 |           4.3 |
| BAN01 | Bánh pía sầu riêng Sóc Trăng   |        12 |            33 |          10.9 |
| DUN01 | Bộ ấm chén gốm Bát Tràng       |         3 |             7 |          12.9 |

*Lưu ý:* Tốc độ bán lấy trung bình 30 ngày gần nhất. Sản phẩm bán chậm nhưng tồn kho 0 vẫn hiện (0 ngày).

## Tỉ lệ khách quay lại theo tháng mua đầu tiên
`sql/khach_quay_lai.sql`

| thang_dau   |   so_khach |   khach_quay_lai |   ty_le_quay_lai |
|:------------|-----------:|-----------------:|-----------------:|
| 2026-10     |         42 |               33 |             78.6 |
| 2026-11     |         16 |                9 |             56.3 |
| 2026-12     |          5 |                2 |             40   |

*Lưu ý:* Không so thẳng các tháng: khách đến từ tháng 10 có gần 3 tháng để quay lại, khách tháng 12 mới có vài ngày. Muốn so công bằng phải cố định cửa sổ (ví dụ: quay lại trong 30 ngày đầu).

## Tỉ lệ đơn bị huỷ theo tháng
`sql/ty_le_huy_theo_thang.sql`

| thang   |   so_don |   so_don_huy |   ty_le_huy |
|:--------|---------:|-------------:|------------:|
| 2026-10 |      100 |           13 |        13   |
| 2026-11 |       79 |            7 |         8.9 |
| 2026-12 |       94 |            9 |         9.6 |

*Lưu ý:* Mỗi tháng chỉ khoảng 100 đơn: 13% so với 9% là chênh 4 đơn, chưa đủ để kết luận tháng 10 có vấn đề.
