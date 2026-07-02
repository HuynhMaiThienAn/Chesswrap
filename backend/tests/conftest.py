import pytest
from unittest.mock import MagicMock, patch
import sys

# 1. Setup a globally mocked Supabase client BEFORE importing main application modules
mock_supabase = MagicMock()

# Make the Supabase methods chainable (mock.table().select().eq().execute())
mock_supabase.table.return_value = mock_supabase
mock_supabase.select.return_value = mock_supabase
mock_supabase.ilike.return_value = mock_supabase
mock_supabase.eq.return_value = mock_supabase
mock_supabase.upsert.return_value = mock_supabase
mock_supabase.update.return_value = mock_supabase

# Mock the execute return structure
mock_response = MagicMock()
mock_response.data = []
mock_supabase.execute.return_value = mock_response

# Inject the mock into sys.modules so app.core.supabase uses it
sys.modules["app.core.supabase"] = MagicMock()
import app.core.supabase
app.core.supabase.supabase = mock_supabase

from fastapi.testclient import TestClient

@pytest.fixture
def mock_db():
    """
    Fixture that exposes the chainable Supabase mock client.
    Allows tests to modify the return data of queries.
    """
    return mock_supabase

@pytest.fixture
def client():
    """
    Exposes a FastAPI TestClient.
    """
    from app.main import app
    return TestClient(app)
