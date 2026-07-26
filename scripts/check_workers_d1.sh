#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test_dir="$(mktemp -d)"
log_file="${test_dir}.workerd.log"
port=8795
server_pid=""

terminate_tree() {
  local parent_pid="$1"
  local child_pid
  while read -r child_pid; do
    if [[ -n "${child_pid}" ]]; then
      terminate_tree "${child_pid}"
    fi
  done < <(pgrep -P "${parent_pid}" 2>/dev/null || true)
  kill "${parent_pid}" 2>/dev/null || true
}

cleanup() {
  if [[ -n "${server_pid}" ]] && kill -0 "${server_pid}" 2>/dev/null; then
    terminate_tree "${server_pid}"
    wait "${server_pid}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

cd "${repo_dir}"
uv run hayate-sql generate examples/workers_d1/queries \
  --output examples/workers_d1/generated_queries.py
uv run ruff format examples/workers_d1/generated_queries.py
git diff --exit-code -- examples/workers_d1/generated_queries.py
uv run hayate-sql check examples/workers_d1/queries \
  --dialect d1 \
  --migrations examples/workers_d1/migrations
uv build --wheel
uv run python scripts/run_pywrangler.py sync
wheel_files=(dist/hayate_sql-*.whl)
if [[ "${#wheel_files[@]}" -ne 1 || ! -f "${wheel_files[0]}" ]]; then
  echo "expected exactly one hayate-sql wheel" >&2
  exit 1
fi
uv pip install \
  --target python_modules \
  --reinstall \
  --no-deps \
  "${wheel_files[0]}"
uv run python scripts/run_pywrangler.py d1 migrations apply DB \
  --local \
  --config wrangler.toml

uv run python scripts/run_pywrangler.py dev \
  --config wrangler.toml \
  --port "${port}" >"${log_file}" 2>&1 &
server_pid=$!

response=""
for _ in {1..60}; do
  if response="$(curl --fail --silent --max-time 2 "http://127.0.0.1:${port}/")"; then
    break
  fi
  if ! kill -0 "${server_pid}" 2>/dev/null; then
    cat "${log_file}"
    exit 1
  fi
  sleep 1
done
if [[ -z "${response}" ]]; then
  cat "${log_file}"
  exit 1
fi

uv run python - "${response}" <<'PY'
import json
import sys

result = json.loads(sys.argv[1])
assert result["exec_rows"] == 1
assert result["one"] == {"id": 1, "value": "bound-value-must-not-reach-telemetry"}
assert result["maybe_one"] is None
assert result["many"] == [result["one"]]
assert len(result["telemetry"]) == 4
for event in result["telemetry"]:
    assert set(event) == {
        "name",
        "fingerprint",
        "duration_ms",
        "succeeded",
        "row_count",
        "error_type",
    }
telemetry = json.dumps(result["telemetry"], sort_keys=True)
assert "bound-value-must-not-reach-telemetry" not in telemetry
assert "SELECT " not in telemetry
assert "INSERT " not in telemetry
print("workerd D1 contracts: :exec :one :one? :many")
print(f"telemetry fields: {sorted(result['telemetry'][0])}")
PY
