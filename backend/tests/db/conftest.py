import pytest

from app.db import connect


@pytest.fixture
def conn():
    connection = connect(":memory:")
    yield connection
    connection.close()
