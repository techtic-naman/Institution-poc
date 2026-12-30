"""Reload the synthetic demo data (`make seed`). Local only.

Deletes all enquiries, cases, exceptions and audit events first.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import settings  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.migrate import upgrade  # noqa: E402
from app.seed import ensure_users, reset_demo  # noqa: E402

if settings.app_env != "local" or engine.url.host not in {None, "", "localhost", "127.0.0.1"}:
    sys.exit("Refusing: this script is local-only. On a server, use Demo admin in the app.")
upgrade(engine)
with SessionLocal() as session:
    ensure_users(session)
    print("Loaded:", reset_demo(session))
