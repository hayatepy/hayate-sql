-- name: list_todos :many
-- column: id int
-- column: title str
-- column: completed int
-- timeout: 100ms
SELECT id, title, completed
FROM todo
ORDER BY id
