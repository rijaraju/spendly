import os
import tempfile

import pytest

import database.db as db

_fd, _test_db_path = tempfile.mkstemp(suffix=".db")
os.close(_fd)
db.DB_PATH = _test_db_path

import app as app_module  # noqa: E402  (import must follow the DB_PATH patch above)


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as test_client:
        yield test_client


def pytest_sessionfinish(session, exitstatus):
    if os.path.exists(_test_db_path):
        os.remove(_test_db_path)
