-- Doanh thu mỗi ngày và trung bình 7 ngày gần nhất (bỏ đơn đã huỷ).
-- Ngày không có đơn nào vẫn phải hiện ra với doanh thu 0, nếu không trung bình 7 "dòng" sẽ không phải 7 "ngày".
-- Vì vậy tạo trước một lịch đủ các ngày bằng CTE đệ quy, rồi LEFT JOIN doanh thu vào.
WITH RECURSIVE lich (ngay) AS (
    SELECT date(MIN(created_at)) FROM orders
    UNION ALL
    SELECT date(ngay, '+1 day') FROM lich
    WHERE ngay < (SELECT date(MAX(created_at)) FROM orders)
),
doanh_thu AS (
    SELECT date(created_at) AS ngay, COUNT(*) AS so_don, SUM(total) AS doanh_thu
    FROM orders
    WHERE status != 'da_huy'
    GROUP BY date(created_at)
)
SELECT
    lich.ngay,
    COALESCE(d.so_don, 0) AS so_don,
    COALESCE(d.doanh_thu, 0) AS doanh_thu,
    ROUND(AVG(COALESCE(d.doanh_thu, 0)) OVER (ORDER BY lich.ngay ROWS BETWEEN 6 PRECEDING AND CURRENT ROW))
        AS tb_7_ngay
FROM lich
LEFT JOIN doanh_thu AS d ON d.ngay = lich.ngay
ORDER BY lich.ngay;
