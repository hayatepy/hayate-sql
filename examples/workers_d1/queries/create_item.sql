-- name: create_item :exec
-- param: id int
-- param: value str
INSERT OR REPLACE INTO items (id, value)
VALUES (?1, ?2)
