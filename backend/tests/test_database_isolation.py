"""Verify that application tests cannot use the user's local database."""

import database


def test_application_and_default_sessions_use_test_database(db_engine):
    import main

    assert db_engine.url.get_backend_name() == "sqlite"
    assert db_engine.url.database == ":memory:"
    assert database.engine is db_engine
    assert main.engine is db_engine
    with database.SessionLocal() as session:
        assert session.get_bind() is db_engine
