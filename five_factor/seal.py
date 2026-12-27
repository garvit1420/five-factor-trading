"""Keep the final test honest.

Opening the 2025-26 data writes a line to test_ledger.json with a fingerprint of every
setting and of the code that makes decisions. If anything changes later, the report says
that the test data had already been seen.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from .config import fingerprint

DECISION_CODE = ("factors.py", "engine.py", "risk.py", "backtest.py")


def system_id(config: dict) -> str:
    digest = hashlib.sha256(fingerprint(config).encode())
    for name in DECISION_CODE:
        text = (Path(__file__).parent / name).read_text(encoding="utf-8")  # newlines are normalised
        digest.update(text.encode())
    return digest.hexdigest()[:12]


def open_test(config: dict, ledger: Path) -> dict:
    """Record this opening if the system is new, and report whether it is the first one ever tested."""
    entries = json.loads(ledger.read_text()) if ledger.exists() else []
    current = system_id(config)
    if current not in [entry["system"] for entry in entries]:
        entries.append({"system": current, "opened": datetime.now().astimezone().isoformat(timespec="seconds")})
        ledger.write_text(json.dumps(entries, indent=2) + "\n")
    return {"system": current, "first_system_tested": entries[0]["system"] == current, "systems_tested": len(entries)}
