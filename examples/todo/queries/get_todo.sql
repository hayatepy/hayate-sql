-- name: get_todo :one?
-- param: id int
-- column: id int
-- column: title str
-- column: completed int
-- timeout: 50ms
SELECT id, title, completed
FROM todo
WHERE id = ?1
