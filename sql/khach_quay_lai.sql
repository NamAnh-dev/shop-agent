-- Khách quay lại theo tháng mua đầu tiên (phân tích "cohort").
-- Mỗi khách thuộc nhóm tháng của đơn đầu tiên; xem trong nhóm đó bao nhiêu % mua từ 2 đơn trở lên.
WITH don_hop_le AS (
    SELECT customer_id, created_at FROM orders WHERE status != 'da_huy'
),
moi_khach AS (
    SELECT
        customer_id,
        strftime('%Y-%m', MIN(created_at)) AS thang_dau,
        COUNT(*) AS so_don
    FROM don_hop_le
    GROUP BY customer_id
)
SELECT
    thang_dau,
    COUNT(*) AS so_khach,
    SUM(so_don >= 2) AS khach_quay_lai,
    ROUND(100.0 * SUM(so_don >= 2) / COUNT(*), 1) AS ty_le_quay_lai
FROM moi_khach
GROUP BY thang_dau
ORDER BY thang_dau;
