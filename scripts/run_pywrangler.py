"""Run Pywrangler while filtering its obsolete Node.js flag."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

SUPPORTED_NODE_MAJOR = 24


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    real_node = shutil.which("node")
    pywrangler = shutil.which("pywrangler")
    if real_node is None or pywrangler is None:
        print("Node.js and Pywrangler are required.", file=sys.stderr)
        return 2

    version = subprocess.run(
        [real_node, "--version"],
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    try:
        major = int(version.removeprefix("v").split(".", 1)[0])
    except ValueError:
        major = None
    if major != SUPPORTED_NODE_MAJOR:
        print(
            f"Node.js {SUPPORTED_NODE_MAJOR} is required; found {version or 'unknown'}.",
            file=sys.stderr,
        )
        return 2

    with tempfile.TemporaryDirectory(prefix="hayate-sql-node-") as raw_shim_dir:
        shim_dir = Path(raw_shim_dir)
        wrapper = shim_dir / "node"
        wrapper.write_text(
            '#!/bin/sh\nexec "$HAYATE_SQL_SHIM_PYTHON" "$HAYATE_SQL_SHIM_SCRIPT" "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        environment = os.environ.copy()
        environment["HAYATE_SQL_REAL_NODE"] = real_node
        environment["HAYATE_SQL_SHIM_PYTHON"] = sys.executable
        environment["HAYATE_SQL_SHIM_SCRIPT"] = str(Path(__file__).with_name("node_compat.py"))
        environment["PATH"] = f"{shim_dir}{os.pathsep}{environment.get('PATH', '')}"
        return subprocess.run([pywrangler, *arguments], check=False, env=environment).returncode


if __name__ == "__main__":
    raise SystemExit(main())
