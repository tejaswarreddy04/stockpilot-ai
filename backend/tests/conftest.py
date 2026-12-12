"""Isolate tests: every pytest run gets a fresh temp SQLite DB (loaded before test modules import the app)."""
import os, tempfile

_tmpdir = tempfile.mkdtemp(prefix="stockpilot-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmpdir}/test_stockpilot.db"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ.pop("TEST_OWNER_EMAIL", None)
