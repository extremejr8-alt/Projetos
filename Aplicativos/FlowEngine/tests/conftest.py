"""Pytest configuration for FlowEngine tests."""

import os
import sqlite3
import tempfile
import threading
import pytest


@pytest.fixture(autouse=True)
def _set_test_scrypt_params(monkeypatch):
    """Ensure test Scrypt parameters are set for all tests.
    
    This fixture runs automatically for all tests and ensures the test
    environment variables are set, unless the test explicitly overrides them.
    """
    # Set test environment to allow test mode
    monkeypatch.setenv("FLOWENGINE_ENV", "test")
    # Enable test mode to allow reduced Scrypt parameters
    monkeypatch.setenv("FLOWENGINE_CREDENTIALS_TEST_MODE", "1")
    # Only set if not already set by the test (e.g., Scrypt validation tests)
    monkeypatch.setenv("FLOWENGINE_SCRYPT_N", "16384")
    monkeypatch.setenv("FLOWENGINE_SCRYPT_R", "8")
    monkeypatch.setenv("FLOWENGINE_SCRYPT_P", "1")


@pytest.fixture
def db_connection():
    """Create a temporary database connection."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    connection = sqlite3.connect(db_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    yield connection
    connection.close()
    os.unlink(db_path)


@pytest.fixture
def db_lock():
    return threading.RLock()


@pytest.fixture
def master_key():
    return "test-master-key-32-bytes-long!!"