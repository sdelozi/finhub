from datetime import date, datetime
from pydantic import BaseModel


# ── Accounts ──────────────────────────────────────────────────────────────────

class AccountOut(BaseModel):
    id: int
    name: str
    account_type: str
    last_imported: datetime | None

    class Config:
        from_attributes = True


# ── Statements ────────────────────────────────────────────────────────────────

class StatementOut(BaseModel):
    id: int
    account_id: int
    month: int
    year: int
    filename: str
    imported_at: datetime
    starting_balance: float | None
    ending_balance: float | None

    class Config:
        from_attributes = True


class StatementBalanceUpdate(BaseModel):
    starting_balance: float | None = None
    ending_balance: float | None = None


# ── Transactions ──────────────────────────────────────────────────────────────

class TransactionOut(BaseModel):
    id: int
    statement_id: int
    account_id: int
    account_name: str | None = None
    date: date
    raw_description: str
    display_name: str
    amount: float
    category: str
    category_override: bool
    original_institution_category: str | None
    transaction_type: str
    notes: str | None
    is_excluded: bool
    created_at: datetime

    class Config:
        from_attributes = True


class TransactionUpdate(BaseModel):
    category: str | None = None
    display_name: str | None = None
    notes: str | None = None
    is_excluded: bool | None = None


# ── Upload ────────────────────────────────────────────────────────────────────

class UploadResult(BaseModel):
    imported: int
    skipped_duplicates: int
    account: str
    month: int
    year: int


# ── Summary ───────────────────────────────────────────────────────────────────

class AccountSummary(BaseModel):
    name: str
    transaction_count: int
    total: float


class MonthlySummary(BaseModel):
    total_spent: float
    total_income: float
    net: float
    by_category: dict[str, float]
    big_box_total: float
    starting_balance: float | None
    ending_balance: float | None
    accounts: list[AccountSummary]
    missing_accounts: list[str] = []


class TrendPoint(BaseModel):
    month: int
    year: int
    label: str
    total_spent: float
    total_income: float
    net: float
    ending_balance: float | None


# ── Category Rules ────────────────────────────────────────────────────────────

class UserCategoryRuleOut(BaseModel):
    id: int
    merchant_pattern: str
    category: str
    created_at: datetime

    class Config:
        from_attributes = True


# ── Google Sheets Export ──────────────────────────────────────────────────────

class ExportRequest(BaseModel):
    month: int
    year: int
    spreadsheet_id: str | None = None


class ExportResult(BaseModel):
    spreadsheet_url: str
    sheet_name: str
