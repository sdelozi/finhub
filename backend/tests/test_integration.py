"""End-to-end integration tests."""
import io
import pytest
from datetime import date, datetime
from freezegun import freeze_time
from models import Account, Statement, Transaction, UserCategoryRule


def _as_cap1(csv_text):
    """Re-express Chase-style test rows as a Capital One CSV (a verified-format vehicle for API tests)."""
    lines = csv_text.strip().split("\n")[1:]
    out = ["Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit"]
    for line in lines:
        d, _, desc, cat, _, amt = line.split(",")
        m, dd, y = d.split("/")
        a = float(amt)
        out.append(f"{y}-{m}-{dd},{y}-{m}-{dd},1234,{desc},{cat},{-a if a < 0 else ''},{a if a > 0 else ''}")
    return "\n".join(out) + "\n"


def _upload(client, filename, content):
    return client.post(
        "/api/upload",
        files=[("files", (filename, io.BytesIO(content.encode("utf-8")), "text/csv"))],
    )


CHASE_CSV = _as_cap1(
    "Transaction Date,Post Date,Description,Category,Type,Amount\n"
    "03/01/2025,03/02/2025,STARBUCKS STORE 123,Food & Drink,Sale,-5.75\n"
    "03/05/2025,03/06/2025,WALMART SUPERCENTER,Shopping,Sale,-42.50\n"
    "03/10/2025,03/11/2025,Netflix.com,Entertainment,Sale,-15.99\n"
    "03/15/2025,03/16/2025,AMAZON PRIME*ABC123,Shopping,Sale,-12.99\n"
    "03/20/2025,03/21/2025,Apartment Rent March,,Sale,-1200.00\n"
)

DISCOVER_CSV = (
    "Trans. Date,Post Date,Description,Amount,Category\n"
    "03/01/2025,03/02/2025,KROGER #0042,29.99,Supermarkets\n"
    "03/05/2025,03/06/2025,SHELL OIL 00123,40.00,Gas\n"
    "03/10/2025,03/11/2025,GEICO AUTO INSURANCE,150.00,Insurance\n"
)

BANK_CSV = (
    "Date,Description,Amount,Balance\n"
    "03/01/2025,PAYROLL DEPOSIT,3000.00,8000.00\n"
    "03/15/2025,GROCERY STORE,-50.00,7950.00\n"
)


class TestScenario1FullMonthImportAndSummary:
    def test_full_scenario(self, client, db):
        # Pre-create all 6 expected accounts for missing_accounts to work
        for name, atype in [
            ("Capital One Savor", "credit_card"),
            ("Apple Card", "credit_card"),
            ("Citi", "credit_card"),
        ]:
            db.add(Account(name=name, account_type=atype))
        db.flush()

        # 1. Upload Chase
        resp = _upload(client, "Chase1234_Activity.csv", CHASE_CSV)
        assert resp.status_code == 200
        assert resp.json()[0]["imported"] == 5

        # 2. Upload Discover
        resp = _upload(client, "Discover-Statement.csv", DISCOVER_CSV)
        assert resp.status_code == 200
        assert resp.json()[0]["imported"] == 3

        # 3. Upload Bank
        resp = _upload(client, "midamerica_checking.csv", BANK_CSV)
        assert resp.status_code == 200
        assert resp.json()[0]["imported"] == 2

        # 4. Get summary
        resp = client.get("/api/summary?month=3&year=2025")
        assert resp.status_code == 200
        data = resp.json()

        # 5. Assertions
        assert data["total_spent"] < 0
        assert data["total_income"] > 0
        assert "Walmart" in data["by_category"]
        assert "Subscriptions" in data["by_category"]
        assert data["starting_balance"] == 8000.0
        assert data["ending_balance"] == 7950.0

        # Missing accounts
        assert len(data["missing_accounts"]) > 0


class TestScenario2DuplicateDetection:
    def test_duplicate_detection(self, client, db):
        resp1 = _upload(client, "Chase1234_Activity.csv", CHASE_CSV)
        assert resp1.status_code == 200
        assert resp1.json()[0]["imported"] == 5

        resp2 = _upload(client, "Chase1234_Activity.csv", CHASE_CSV)
        assert resp2.status_code == 200
        data = resp2.json()[0]
        assert data["imported"] == 0
        assert data["skipped_duplicates"] == 5

        count = db.query(Transaction).count()
        assert count == 5


class TestScenario3CategoryOverridePersists:
    def test_category_override(self, client, db):
        # Upload Chase CSV with McDonald's (not in our test CSV, so use a custom one)
        csv = _as_cap1(
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/15/2025,03/16/2025,MCDONALD'S,Food,Sale,-8.50\n"
        )
        resp = _upload(client, "Chase_Activity.csv", csv)
        assert resp.status_code == 200

        # Find the transaction
        txns_resp = client.get("/api/transactions?search=mcdonald")
        txn = txns_resp.json()["items"][0]
        assert txn["category"] == "Restaurants"

        # Override to Misc
        client.patch(f"/api/transactions/{txn['id']}", json={"category": "Misc"})

        # Verify rule created
        rules = client.get("/api/settings/category-rules").json()
        assert any(r["category"] == "Misc" and "mcdonald" in r["merchant_pattern"] for r in rules)

        # Upload another CSV with another McDonald's (different date to avoid dedup)
        csv2 = _as_cap1(
            "Transaction Date,Post Date,Description,Category,Type,Amount\n"
            "03/20/2025,03/21/2025,MCDONALD'S #2,Food,Sale,-9.00\n"
        )
        resp2 = _upload(client, "Chase_Activity_2.csv", csv2)
        assert resp2.status_code == 200

        # New transaction should be categorized via user rule
        txns_resp2 = client.get("/api/transactions?search=mcdonald")
        items = txns_resp2.json()["items"]
        new_txn = [t for t in items if t["amount"] == -9.0][0]
        assert new_txn["category"] == "Misc"


class TestScenario4TrendYearBoundary:
    @freeze_time("2025-03-01")
    def test_year_boundary(self, client, db):
        # Seed transactions across year boundary
        account = Account(name="Chase Prime Visa", account_type="credit_card")
        db.add(account)
        db.flush()

        for y, m in [(2024, 10), (2024, 11), (2024, 12), (2025, 1), (2025, 2)]:
            stmt = Statement(
                account_id=account.id, month=m, year=y,
                filename=f"chase_{y}_{m}.csv",
            )
            db.add(stmt)
            db.flush()
            db.add(Transaction(
                statement_id=stmt.id, account_id=account.id,
                date=date(y, m, 15), raw_description="STORE",
                display_name="Store", amount=-50.0,
                category="Misc", transaction_type="charge",
            ))
        db.flush()

        resp = client.get("/api/trend?months=6")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 6
        # First point should be from 2024
        assert data[0]["year"] == 2024


class TestScenario5InternalTransferAutoExclusion:
    def test_auto_exclusion(self, client, db):
        csv = (
            "Date,Description,Amount,Balance\n"
            "03/15/2025,Chase Card Payment,-200.00,4800.00\n"
            "03/16/2025,GROCERY STORE,-50.00,4750.00\n"
        )
        resp = _upload(client, "midamerica_checking.csv", csv)
        assert resp.status_code == 200

        # Check the transfer is excluded
        txns = client.get("/api/transactions?show_excluded=true").json()["items"]
        transfer = [t for t in txns if "Chase Card" in t["display_name"]]
        assert len(transfer) == 1
        assert transfer[0]["is_excluded"] is True

        # Summary should not include the transfer
        summary = client.get("/api/summary?month=3&year=2025").json()
        # Only the grocery store should be in total_spent
        assert summary["total_spent"] == -50.0


class TestScenario6MissingAccounts:
    def test_missing_accounts(self, client, db):
        # Create 6 accounts
        accounts = [
            ("Chase Prime Visa", "credit_card"),
            ("Discover", "credit_card"),
            ("Apple Card", "credit_card"),
            ("Capital One Savor", "credit_card"),
            ("Citi", "credit_card"),
            ("1st MidAmerica CU", "bank_account"),
        ]
        for name, atype in accounts:
            db.add(Account(name=name, account_type=atype))
        db.flush()

        # Upload only Chase data
        resp = _upload(client, "Chase1234_Activity.csv", CHASE_CSV)
        assert resp.status_code == 200

        summary = client.get("/api/summary?month=3&year=2025").json()
        assert len(summary["missing_accounts"]) == 5


class TestScenario7LocalCsvExport:
    """Scenario 7 — CSV export produces a valid downloadable file."""

    def test_csv_export_returns_file(self, client, sample_account_bank,
                                      sample_account_chase, sample_statement,
                                      sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/csv")
        assert "finhub_2025-03.csv" in resp.headers.get("content-disposition", "")

    def test_csv_export_content(self, client, sample_account_bank,
                                 sample_account_chase, sample_statement,
                                 sample_transactions):
        resp = client.post("/api/export/csv", json={"month": 3, "year": 2025})
        text = resp.content.decode("utf-8-sig")
        assert "FinHub Export" in text
        assert "Total Spent" in text
        assert "Category" in text
        assert "Starbucks" in text
        assert "Chase Card" not in text

    def test_csv_export_empty_month(self, client):
        resp = client.post("/api/export/csv", json={"month": 1, "year": 2000})
        assert resp.status_code == 200
        text = resp.content.decode("utf-8-sig")
        assert "FinHub Export" in text
