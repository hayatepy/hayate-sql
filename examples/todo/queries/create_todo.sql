-- name: create_todo :exec
-- param: id int
-- param: title str
INSERT INTO todo (id, title)
VALUES (?1, ?2)
