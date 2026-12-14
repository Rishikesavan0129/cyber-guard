import os

os.environ.setdefault("JWT_SECRET", "test-secret-key-for-ci-only-0123456789")
os.environ.setdefault("API_USER", "tester")
os.environ.setdefault("API_PASSWORD", "tester-pass")
os.environ.setdefault("MODEL_BACKEND", "stub")
os.environ.setdefault("RATE_LIMIT", "1000/minute")
import tempfile
os.environ.setdefault("AUDIT_DB", os.path.join(tempfile.mkdtemp(), "audit.db"))
