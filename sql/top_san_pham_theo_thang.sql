-- 3 sản phẩm có doanh thu cao nhất mỗi tháng.
-- RANK() đánh số thứ hạng RIÊNG trong từng tháng (PARTITION BY thang).
WITH theo_thang AS (
    SELECT
        strftime('%Y-%m', o.created_at) AS thang,
        p.name AS san_pham,
        SUM(i.quantity) AS so_luong,
        SUM(i.quantity * i.unit_price) AS doanh_thu
    FROM order_items AS i
    JOIN orders AS o ON o.id = i.order_id
    JOIN products AS p ON p.id = i.product_id
    WHERE o.status != 'da_huy'
    GROUP BY thang, p.id
),
xep_hang AS (
    SELECT *, RANK() OVER (PARTITION BY thang ORDER BY doanh_thu DESC) AS hang
    FROM theo_thang
)
SELECT thang, hang, san_pham, so_luong, doanh_thu
FROM xep_hang
WHERE hang <= 3
ORDER BY thang, hang;
