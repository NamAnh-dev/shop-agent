-- Tỉ lệ đơn bị huỷ mỗi tháng. AVG của một biểu thức đúng / sai (1 / 0) chính là tỉ lệ.
SELECT
    strftime('%Y-%m', created_at) AS thang,
    COUNT(*) AS so_don,
    SUM(status = 'da_huy') AS so_don_huy,
    ROUND(100.0 * AVG(status = 'da_huy'), 1) AS ty_le_huy
FROM orders
GROUP BY thang
ORDER BY thang;
