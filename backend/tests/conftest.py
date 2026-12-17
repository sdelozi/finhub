"""Shared test fixtures for FinHub backend tests."""
from __future__ import annotations

import sys
import os
from importlib import import_module
from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure backend is on sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import database
from database import Base, get_db
from models import Account, Statement, Transaction

database.engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
database.SessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=database.engine
)


@pytest.fixture(scope="session")
def db_engine():
    engine = database.engine
    Base.metadata.create_all(bind=engine)
    # Application import creates tables; do it before any test transaction.
    import_module("main")

    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db(db_engine):
    connection = db_engine.connect()
    transaction = connection.begin()
    # SQLite's legacy transaction mode does not start a transaction for a
    # SAVEPOINT; explicitly begin one so releasing it cannot commit test data.
    connection.exec_driver_sql("BEGIN")
    session = Session(bind=connection)

    # Begin nested so session.commit() inside application code
    # doesn't actually commit to connection
    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(s, trans):
        nonlocal nested
        if trans.nested and not trans._parent.nested:
            nested = connection.begin_nested()

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture(scope="function")
def client(db):
    from fastapi.testclient import TestClient
    from main import app

    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def sample_account_bank(db):
    account = Account(name="1st MidAmerica CU", account_type="bank_account")
    db.add(account)
    db.flush()
    return account


@pytest.fixture(scope="function")
def sample_account_chase(db):
    account = Account(name="Chase Prime Visa", account_type="credit_card")
    db.add(account)
    db.flush()
    return account


@pytest.fixture(scope="function")
def sample_statement(db, sample_account_chase):
    stmt = Statement(
        account_id=sample_account_chase.id,
        month=3,
        year=2025,
        filename="test.csv",
        imported_at=datetime(2025, 3, 15, 12, 0, 0),
    )
    db.add(stmt)
    db.flush()
    return stmt


@pytest.fixture(scope="function")
def sample_transactions(db, sample_statement, sample_account_chase):
    txns = [
        Transaction(
            statement_id=sample_statement.id,
            account_id=sample_account_chase.id,
            date=date(2025, 3, 1),
            raw_description="STARBUCKS STORE 123",
            display_name="Starbucks Store 123",
            amount=-5.75,
            category="Restaurants",
            transaction_type="charge",
        ),
        Transaction(
            statement_id=sample_statement.id,
            account_id=sample_account_chase.id,
            date=date(2025, 3, 5),
            raw_description="KROGER #0042",
            display_name="Kroger #0042",
            amount=-85.23,
            category="Grocery",
            transaction_type="charge",
        ),
        Transaction(
            statement_id=sample_statement.id,
            account_id=sample_account_chase.id,
            date=date(2025, 3, 10),
            raw_description="PAYMENT THANK YOU",
            display_name="Payment Thank You",
            amount=500.00,
            category="Misc",
            transaction_type="payment",
        ),
        Transaction(
            statement_id=sample_statement.id,
            account_id=sample_account_chase.id,
            date=date(2025, 3, 12),
            raw_description="CHASE CARD PAYMENT",
            display_name="Chase Card Payment",
            amount=-200.00,
            category="Internal Transfer",
            transaction_type="charge",
            is_excluded=True,
        ),
        Transaction(
            statement_id=sample_statement.id,
            account_id=sample_account_chase.id,
            date=date(2025, 3, 20),
            raw_description="WALMART SUPERCENTER",
            display_name="Walmart Supercenter",
            amount=-42.50,
            category="Walmart",
            transaction_type="charge",
            notes="Weekly shopping",
        ),
    ]
    for t in txns:
        db.add(t)
    db.flush()
    return txns
