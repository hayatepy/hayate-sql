-- name: list_items :many
-- column: id int
-- column: value str
SELECT id, value
FROM items
ORDER BY id
