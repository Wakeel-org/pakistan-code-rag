#!/usr/bin/env python3
"""Create pk_legal_v2 collection (section-enriched payloads)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

env = {**os.environ, "QDRANT_COLLECTION": "pk_legal_v2"}
script = Path(__file__).resolve().parent / "init_qdrant.py"
raise SystemExit(subprocess.call([sys.executable, str(script)], env=env))
