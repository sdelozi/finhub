"""Tests for auto-categorization engine."""
import pytest
from categorizer import categorize, categorize_batch, CATEGORIES, BIG_BOX_CATEGORIES
from models import UserCategoryRule


# ── Section A: Single-category keyword matches ────────────────────────────────

class TestCategorizerKeywordMatches:
    @pytest.mark.parametrize("desc,amount,account_type,expected", [
        ("CVS pharmacy", -10.0, "credit_card", "Pharmacy"),
        ("Walgreens #1234", -10.0, "credit_card", "Pharmacy"),
        ("Express Scripts Rx", -10.0, "credit_card", "Pharmacy"),
        ("ALDI Grocery Store", -10.0, "credit_card", "Grocery"),
        ("Kroger #0042", -10.0, "credit_card", "Grocery"),
        ("Trader Joe's", -10.0, "credit_card", "Grocery"),
        ("McDonald's", -10.0, "credit_card", "Restaurants"),
        ("DoorDash*Chipotle", -10.0, "credit_card", "Restaurants"),
        ("Starbucks Store #123", -10.0, "credit_card", "Restaurants"),
        ("Shell Oil 00123", -10.0, "credit_card", "Gas"),
        ("QuikTrip #42", -10.0, "credit_card", "Gas"),
        ("Casey's General Store", -10.0, "credit_card", "Gas"),
        ("Ameren Electric", -10.0, "credit_card", "Utilities"),
        ("AT&T Wireless Bill", -10.0, "credit_card", "Utilities"),
        ("Xfinity Internet", -10.0, "credit_card", "Utilities"),
        ("Apartment Rent March", -10.0, "credit_card", "Rent"),
        ("Property Management LLC", -10.0, "credit_card", "Rent"),
        ("Netflix.com", -10.0, "credit_card", "Subscriptions"),
        ("Spotify Premium", -10.0, "credit_card", "Subscriptions"),
        ("Amazon Prime*ABC123", -10.0, "credit_card", "Subscriptions"),
        ("APPLE.COM/BILL", -10.0, "credit_card", "Apple / iCloud"),
        ("iCloud Storage", -10.0, "credit_card", "Apple / iCloud"),
        ("AppleCare Protection", -10.0, "credit_card", "Apple / iCloud"),
        ("Geico Auto Insurance", -10.0, "credit_card", "Insurance"),
        ("State Farm", -10.0, "credit_card", "Insurance"),
        ("Walmart Supercenter", -10.0, "credit_card", "Walmart"),
        ("Wal-Mart #4521", -10.0, "credit_card", "Walmart"),
        ("Target Store", -10.0, "credit_card", "Target"),
        ("Amazon.com*XYZ123", -10.0, "credit_card", "Amazon"),
        ("AMZN Mktp US", -10.0, "credit_card", "Amazon"),
        ("Sam's Club #6274", -10.0, "credit_card", "Sam's Club"),
        ("Sams Club", -10.0, "credit_card", "Sam's Club"),
        ("Payroll Direct Deposit", 1500.0, "bank_account", "Extra Income"),
        ("IRS TREAS 310 TAX REF", 3000.0, "bank_account", "Extra Income"),
        ("Zelle From John Smith", 200.0, "bank_account", "Extra Income"),
        ("Chase Card Payment", -200.0, "bank_account", "Internal Transfer"),
        ("Credit Card Payment", -200.0, "bank_account", "Internal Transfer"),
        ("Random unknown merchant XYZ", -10.0, "credit_card", "Misc"),
    ])
    def test_keyword_match(self, desc, amount, account_type, expected):
        result = categorize(desc, "", amount, account_type)
        assert result == expected


# ── Section B: Priority conflicts ─────────────────────────────────────────────

class TestCategorizerPriority:
    @pytest.mark.parametrize("desc,expected", [
        ("Walmart Pharmacy", "Walmart"),
        ("Target Grocery", "Target"),
        ("Sam's Club Pharmacy", "Sam's Club"),
        ("Amazon Prime Video", "Subscriptions"),
        ("Apple.com/bill iTunes", "Apple / iCloud"),
        ("apple music subscription", "Subscriptions"),
    ])
    def test_priority_ordering(self, desc, expected):
        result = categorize(desc, "", -10.0, "credit_card")
        assert result == expected


# ── Section C: Extra Income guards ────────────────────────────────────────────

class TestExtraIncomeGuards:
    def test_income_keyword_negative_amount_bank(self):
        result = categorize("Payroll Direct Deposit", "", -1500.0, "bank_account")
        assert result != "Extra Income"

    def test_income_keyword_positive_credit_card(self):
        result = categorize("Payroll Direct Deposit", "", 1500.0, "credit_card")
        assert result != "Extra Income"

    def test_income_keyword_positive_bank(self):
        result = categorize("IRS TREAS 310", "", 3000.0, "bank_account")
        assert result == "Extra Income"


# ── Section D: Internal Transfer guard ────────────────────────────────────────

class TestInternalTransferGuard:
    def test_transfer_keyword_credit_card(self):
        result = categorize("Chase Card Payment", "", -200.0, "credit_card")
        assert result != "Internal Transfer"


# ── Section E: Venmo/Zelle direction ──────────────────────────────────────────

class TestVenmoZelleDirection:
    def test_zelle_to_negative_bank(self):
        result = categorize("Zelle To Jane Smith", "", -50.0, "bank_account")
        assert result == "Misc"

    def test_venmo_to_negative_bank(self):
        result = categorize("Venmo To Chris", "", -30.0, "bank_account")
        assert result == "Misc"

    def test_zelle_from_positive_bank(self):
        result = categorize("Zelle From Jane", "", 100.0, "bank_account")
        assert result == "Extra Income"


# ── Section F: Case insensitivity ─────────────────────────────────────────────

class TestCaseInsensitivity:
    @pytest.mark.parametrize("desc,expected", [
        ("NETFLIX.COM", "Subscriptions"),
        ("walgreens 24HR", "Pharmacy"),
        ("SHELL STATION", "Gas"),
    ])
    def test_case_insensitive(self, desc, expected):
        result = categorize(desc, "", -10.0, "credit_card")
        assert result == expected


# ── Section G: categorize_batch ───────────────────────────────────────────────

class TestCategorizeBatch:
    def test_batch_mixed(self):
        rows = [
            {"display_name": "Starbucks", "raw_description": "STARBUCKS", "amount": -5.0},
            {"display_name": "Shell", "raw_description": "SHELL", "amount": -40.0},
            {"display_name": "Unknown store", "raw_description": "UNKNOWN", "amount": -10.0},
        ]
        result = categorize_batch(rows, "credit_card")
        assert result[0]["category"] == "Restaurants"
        assert result[1]["category"] == "Gas"
        assert result[2]["category"] == "Misc"

    def test_batch_empty(self):
        result = categorize_batch([], "credit_card")
        assert result == []


# ── Section H: User rule override ─────────────────────────────────────────────

class TestUserRuleOverride:
    def test_user_rule_wins(self, db):
        rule = UserCategoryRule(
            merchant_pattern="acme store",
            category="Retail",
        )
        db.add(rule)
        db.flush()
        result = categorize("Acme Store Inc", "", -10.0, "credit_card", db=db)
        assert result == "Retail"

    def test_user_rule_overrides_default(self, db):
        rule = UserCategoryRule(
            merchant_pattern="walgreens",
            category="Retail",
        )
        db.add(rule)
        db.flush()
        result = categorize("Walgreens #123", "", -10.0, "credit_card", db=db)
        assert result == "Retail"

    def test_no_db_uses_defaults(self):
        result = categorize("Walgreens #123", "", -10.0, "credit_card", db=None)
        assert result == "Pharmacy"

    def test_user_rule_no_match_uses_default(self, db):
        rule = UserCategoryRule(
            merchant_pattern="zzzzzz no match",
            category="Retail",
        )
        db.add(rule)
        db.flush()
        result = categorize("Walgreens #123", "", -10.0, "credit_card", db=db)
        assert result == "Pharmacy"


# ── Constants ─────────────────────────────────────────────────────────────────

class TestConstants:
    def test_categories_list(self):
        assert len(CATEGORIES) == 17
        assert "Misc" in CATEGORIES
        assert "Internal Transfer" in CATEGORIES

    def test_big_box_categories(self):
        assert BIG_BOX_CATEGORIES == {"Walmart", "Target", "Amazon", "Sam's Club"}
