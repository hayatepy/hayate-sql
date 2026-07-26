-- name: find_item :one?
-- param: id int
-- column: id int
-- column: value str
SELECT id, value
FROM items
WHERE id = ?1
