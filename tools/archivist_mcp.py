#!/usr/bin/env python3
"""Direct stdio MCP server shim for local source checkouts and Glama container entrypoints."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from archivist_harness.mcp_server import serve  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(serve())
