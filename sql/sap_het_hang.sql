-- Sản phẩm sắp hết hàng: với tốc độ bán 30 ngày gần nhất, tồn kho hiện tại còn đủ bán bao nhiêu ngày?
-- "Gần nhất" tính từ ngày của đơn cuối cùng trong dữ liệu (không dùng ngày hôm nay),
-- để chạy lại lúc nào cũng ra cùng kết quả.
-- Tham số :so_ngay là ngưỡng cảnh báo (ví dụ 14 ngày).
WITH moc AS (
    SELECT date(MAX(created_at), '-30 days') AS tu_ngay FROM orders
),
da_ban AS (
    SELECT i.product_id, SUM(i.quantity) AS ban_30_ngay
    FROM order_items AS i
    JOIN orders AS o ON o.id = i.order_id
    WHERE o.status != 'da_huy' AND date(o.created_at) > (SELECT tu_ngay FROM moc)
    GROUP BY i.product_id
)
SELECT
    p.id AS ma,
    p.name AS san_pham,
    p.stock AS ton_kho,
    d.ban_30_ngay,
    ROUND(p.stock / (d.ban_30_ngay / 30.0), 1) AS con_du_ngay
FROM products AS p
JOIN da_ban AS d ON d.product_id = p.id
WHERE p.stock / (d.ban_30_ngay / 30.0) < :so_ngay
ORDER BY con_du_ngay;
