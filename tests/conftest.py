import os, sys, tempfile

# env must be set BEFORE importing app
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_MOCK"] = "true"
os.environ["EXECUTION_MODE"] = "inline"
os.environ["STORAGE_BACKEND"] = "memory"
os.environ["LLM_API_KEY"] = ""

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from app.db import init_db


@pytest.fixture(scope="session", autouse=True)
def _db():
    init_db()
    yield
