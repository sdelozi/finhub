"""
FinHub — FastAPI application entry point.
All API routes are defined here.
"""
from __future__ import annotations

import calendar
import csv
import io
from datetime import datetime, date
from typing import Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import Account, Statement, Transaction, UserCategoryRule
from schemas import (
    AccountOut,
    AccountSummary,
    ExportCsvRequest,
    MonthlySummary,
    StatementBalanceUpdate,
    StatementOut,
    TransactionOut,
    TransactionUpdate,
    TrendPoint,
    UploadResult,
    UserCategoryRuleOut,
)
from parsers import ACCOUNT_MAP, detect_and_parse
from categorizer import CATEGORIES, BIG_BOX_CATEGORIES, categorize_batch

# ── Create tables ─────────────────────────────────────────────────────────────
Base.metadata.create_all(bind=engine)

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(title="FinHub", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ═══════════════════════════════════════════════════════════════════════════════
# UPLOAD
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/upload", response_model=list[UploadResult])
async def upload_statements(
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    results: list[UploadResult] = []

    for file in files:
        raw_bytes = await file.read()
        filename = file.filename or "unknown"

        try:
            account_name, parsed_rows, start_bal, end_bal = detect_and_parse(filename, raw_bytes)
        except Exception as e:
            db.rollback()
            raise HTTPException(status_code=400, detail=f"Failed to parse '{filename}': {e}")

        # Ensure account exists
        account = db.query(Account).filter(Account.name == account_name).first()
        if not account:
            info = ACCOUNT_MAP.get(account_name, {})
            account = Account(
                name=account_name,
                account_type=info.get("account_type", "credit_card"),
            )
            db.add(account)
            db.flush()

        # Auto-categorize
        parsed_rows = categorize_batch(parsed_rows, account.account_type, db=db)

        if not parsed_rows:
            db.rollback()
            raise HTTPException(status_code=400, detail=f"No transactions found in '{filename}'.")

        # Determine month/year from the majority of transaction dates
        dates = [r["date"] for r in parsed_rows]
        month_counts: dict[tuple[int, int], int] = {}
        for d in dates:
            key = (d.year, d.month)
            month_counts[key] = month_counts.get(key, 0) + 1
        dominant_ym = max(month_counts, key=month_counts.get)  # type: ignore[arg-type]
        stmt_year, stmt_month = dominant_ym

        # autoflush is off: make rows from earlier files in this request visible to the dedupe query
        db.flush()
        existing = set()
        existing_txns = (
            db.query(Transaction.date, Transaction.raw_description, Transaction.amount)
            .filter(Transaction.account_id == account.id)
            .all()
        )
        for t in existing_txns:
            existing.add((t.date, t.raw_description, round(t.amount, 2)))

        exact_statement = (
            db.query(Statement)
            .filter(
                Statement.account_id == account.id,
                Statement.month == stmt_month,
                Statement.year == stmt_year,
                Statement.filename == filename,
            )
            .first()
        )
        if exact_statement:
            results.append(UploadResult(
                imported=0,
                skipped_duplicates=len(parsed_rows),
                account=account_name,
                month=stmt_month,
                year=stmt_year,
            ))
            continue

        new_keys = {
            (row["date"], row["raw_description"], round(row["amount"], 2))
            for row in parsed_rows
        }
        if existing.issuperset(new_keys):
            skipped = sum(
                1
                for row in parsed_rows
                if (row["date"], row["raw_description"], round(row["amount"], 2)) in existing
            )
            results.append(UploadResult(
                imported=0,
                skipped_duplicates=skipped,
                account=account_name,
                month=stmt_month,
                year=stmt_year,
            ))
            continue

        # Create statement record
        statement = Statement(
            account_id=account.id,
            month=stmt_month,
            year=stmt_year,
            filename=filename,
            imported_at=datetime.utcnow(),
            starting_balance=start_bal,
            ending_balance=end_bal,
        )
        db.add(statement)
        db.flush()

        # Deduplicate against existing transactions for this account.
        imported = 0
        skipped = 0
        for row in parsed_rows:
            key = (row["date"], row["raw_description"], round(row["amount"], 2))
            if key in existing:
                skipped += 1
                continue

            txn = Transaction(
                statement_id=statement.id,
                account_id=account.id,
                date=row["date"],
                raw_description=row["raw_description"],
                display_name=row["display_name"],
                amount=row["amount"],
                category=row.get("category", "Misc"),
                category_override=False,
                original_institution_category=row.get("original_institution_category"),
                transaction_type=row.get("transaction_type", "charge"),
                is_excluded=(row.get("category") == "Internal Transfer"),
                created_at=datetime.utcnow(),
            )
            db.add(txn)
            imported += 1

        account.last_imported = datetime.utcnow()

        results.append(UploadResult(
            imported=imported,
            skipped_duplicates=skipped,
            account=account_name,
            month=stmt_month,
            year=stmt_year,
        ))

    db.commit()
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# TRANSACTIONS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/transactions", response_model=dict)
def get_transactions(
    month: Optional[int] = None,
    year: Optional[int] = None,
    account_id: Optional[int] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    show_excluded: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).join(Account)

    if month:
        q = q.filter(extract("month", Transaction.date) == month)
    if year:
        q = q.filter(extract("year", Transaction.date) == year)
    if account_id:
        q = q.filter(Transaction.account_id == account_id)
    if category:
        q = q.filter(Transaction.category == category)
    if search:
        like = f"%{search}%"
        q = q.filter(
            (Transaction.display_name.ilike(like))
            | (Transaction.raw_description.ilike(like))
        )
    if not show_excluded:
        q = q.filter(Transaction.is_excluded == False)

    total = q.count()
    txns = (
        q.order_by(Transaction.date.asc(), Transaction.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for t in txns:
        out = TransactionOut.model_validate(t)
        out.account_name = t.account.name
        items.append(out)

    return {
        "items": [i.model_dump() for i in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


@app.patch("/api/transactions/{txn_id}", response_model=TransactionOut)
def update_transaction(
    txn_id: int,
    body: TransactionUpdate,
    db: Session = Depends(get_db),
):
    txn = db.query(Transaction).filter(Transaction.id == txn_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if body.category is not None:
        txn.category = body.category
        txn.category_override = True
        # Persist user rule for future imports
        pattern = txn.display_name.lower().strip()
        existing_rule = (
            db.query(UserCategoryRule)
            .filter(UserCategoryRule.merchant_pattern == pattern)
            .first()
        )
        if existing_rule:
            existing_rule.category = body.category
        else:
            db.add(UserCategoryRule(
                merchant_pattern=pattern,
                category=body.category,
                created_at=datetime.utcnow(),
            ))

    if body.display_name is not None:
        txn.display_name = body.display_name
    if body.notes is not None:
        txn.notes = body.notes
    if body.is_excluded is not None:
        txn.is_excluded = body.is_excluded

    db.commit()
    db.refresh(txn)
    out = TransactionOut.model_validate(txn)
    out.account_name = txn.account.name
    return out


# ═══════════════════════════════════════════════════════════════════════════════
# SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/summary", response_model=MonthlySummary)
def get_summary(
    month: int = Query(...),
    year: int = Query(...),
    db: Session = Depends(get_db),
):
    txns = (
        db.query(Transaction)
        .filter(
            extract("month", Transaction.date) == month,
            extract("year", Transaction.date) == year,
            Transaction.is_excluded == False,
        )
        .all()
    )

    total_spent = sum(t.amount for t in txns if t.amount < 0)
    total_income = sum(t.amount for t in txns if t.amount > 0)
    net = total_spent + total_income

    by_category: dict[str, float] = {}
    for t in txns:
        by_category[t.category] = by_category.get(t.category, 0) + t.amount

    big_box_total = sum(
        by_category.get(cat, 0) for cat in BIG_BOX_CATEGORIES
    )

    # Balance from bank statements
    bank_stmt = (
        db.query(Statement)
        .join(Account)
        .filter(
            Account.account_type == "bank_account",
            Statement.month == month,
            Statement.year == year,
        )
        .first()
    )
    starting_balance = bank_stmt.starting_balance if bank_stmt else None
    ending_balance = bank_stmt.ending_balance if bank_stmt else None

    # Per-account summaries
    accounts_data: dict[int, dict] = {}
    for t in txns:
        if t.account_id not in accounts_data:
            accounts_data[t.account_id] = {
                "name": t.account.name,
                "transaction_count": 0,
                "total": 0.0,
            }
        accounts_data[t.account_id]["transaction_count"] += 1
        accounts_data[t.account_id]["total"] += t.amount

    account_summaries = [
        AccountSummary(**d) for d in accounts_data.values()
    ]

    # Check which accounts have missing data this month
    all_accounts = db.query(Account).all()
    uploaded_account_ids = set(accounts_data.keys())
    missing = [a.name for a in all_accounts if a.id not in uploaded_account_ids]

    return MonthlySummary(
        total_spent=round(total_spent, 2),
        total_income=round(total_income, 2),
        net=round(net, 2),
        by_category={k: round(v, 2) for k, v in by_category.items()},
        big_box_total=round(big_box_total, 2),
        starting_balance=starting_balance,
        ending_balance=ending_balance,
        accounts=account_summaries,
        missing_accounts=missing,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# TREND
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/trend", response_model=list[TrendPoint])
def get_trend(
    months: int = Query(6, ge=1, le=24),
    db: Session = Depends(get_db),
):
    now = datetime.utcnow()
    points: list[TrendPoint] = []

    for i in range(months - 1, -1, -1):
        # Walk backwards i months
        m = now.month - i
        y = now.year
        while m <= 0:
            m += 12
            y -= 1

        txns = (
            db.query(Transaction)
            .filter(
                extract("month", Transaction.date) == m,
                extract("year", Transaction.date) == y,
                Transaction.is_excluded == False,
            )
            .all()
        )

        total_spent = sum(t.amount for t in txns if t.amount < 0)
        total_income = sum(t.amount for t in txns if t.amount > 0)

        bank_stmt = (
            db.query(Statement)
            .join(Account)
            .filter(
                Account.account_type == "bank_account",
                Statement.month == m,
                Statement.year == y,
            )
            .first()
        )
        ending_balance = bank_stmt.ending_balance if bank_stmt else None

        points.append(TrendPoint(
            month=m,
            year=y,
            label=f"{calendar.month_abbr[m]} {y}",
            total_spent=round(total_spent, 2),
            total_income=round(total_income, 2),
            net=round(total_spent + total_income, 2),
            ending_balance=ending_balance,
        ))

    return points


# ═══════════════════════════════════════════════════════════════════════════════
# ACCOUNTS
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/accounts", response_model=list[AccountOut])
def get_accounts(db: Session = Depends(get_db)):
    return db.query(Account).order_by(Account.name).all()


# ═══════════════════════════════════════════════════════════════════════════════
# STATEMENT BALANCES
# ═══════════════════════════════════════════════════════════════════════════════

@app.patch("/api/statements/{stmt_id}/balances", response_model=StatementOut)
def update_statement_balances(
    stmt_id: int,
    body: StatementBalanceUpdate,
    db: Session = Depends(get_db),
):
    stmt = db.query(Statement).filter(Statement.id == stmt_id).first()
    if not stmt:
        raise HTTPException(status_code=404, detail="Statement not found")
    if body.starting_balance is not None:
        stmt.starting_balance = body.starting_balance
    if body.ending_balance is not None:
        stmt.ending_balance = body.ending_balance
    db.commit()
    db.refresh(stmt)
    return stmt


# ═══════════════════════════════════════════════════════════════════════════════
# LOCAL CSV EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/export/csv")
def export_csv(
    month: Optional[int] = Query(None),
    year: Optional[int] = Query(None),
    account_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Transaction).join(Account).join(Statement)
    if month is not None:
        query = query.filter(extract("month", Transaction.date) == month)
    if year is not None:
        query = query.filter(extract("year", Transaction.date) == year)
    if account_id is not None:
        query = query.filter(Transaction.account_id == account_id)

    transactions = (
        query.order_by(Transaction.date.asc(), Statement.id.asc(), Transaction.id.asc()).all()
    )

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow([
        "transaction_id",
        "date",
        "account",
        "source_statement",
        "description",
        "signed_amount",
        "transaction_type",
        "category",
        "notes",
        "is_excluded",
    ])
    for transaction in transactions:
        writer.writerow([
            transaction.id,
            transaction.date.isoformat(),
            transaction.account.name,
            transaction.statement.filename,
            transaction.raw_description,
            f"{transaction.amount:.2f}",
            transaction.transaction_type,
            transaction.category,
            transaction.notes or "",
            "true" if transaction.is_excluded else "false",
        ])

    output.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="finhub-transactions.csv"'}
    return StreamingResponse(
        iter([output.getvalue().encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers=headers,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# CSV REPORT EXPORT
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/export/csv")
def export_report_csv(
    body: ExportCsvRequest,
    db: Session = Depends(get_db),
):
    import csv
    import io

    txns = (
        db.query(Transaction)
        .join(Account)
        .filter(
            extract("month", Transaction.date) == body.month,
            extract("year", Transaction.date) == body.year,
            Transaction.is_excluded == False,
        )
        .order_by(Transaction.date.asc())
        .all()
    )

    summary = get_summary(month=body.month, year=body.year, db=db)
    month_label = f"{calendar.month_name[body.month]} {body.year}"

    buf = io.StringIO()
    writer = csv.writer(buf)

    # Section 1 — title
    writer.writerow([f"FinHub Export \u2014 {month_label}"])
    writer.writerow([])

    # Section 2 — totals
    writer.writerow(["Total Spent", "Total Income", "Net", "Starting Balance", "Ending Balance"])
    writer.writerow([
        summary.total_spent,
        summary.total_income,
        summary.net,
        summary.starting_balance if summary.starting_balance is not None else "",
        summary.ending_balance if summary.ending_balance is not None else "",
    ])
    writer.writerow([])

    # Section 4 — category breakdown
    writer.writerow(["Category", "Amount"])
    sorted_cats = sorted(summary.by_category.items(), key=lambda x: x[1])
    for cat, amt in sorted_cats:
        writer.writerow([cat, amt])
    writer.writerow([])

    # Section 6 — big box
    writer.writerow(["Amazon", "Walmart", "Target", "Sam's Club", "Combined Total"])
    writer.writerow([
        summary.by_category.get("Amazon", 0),
        summary.by_category.get("Walmart", 0),
        summary.by_category.get("Target", 0),
        summary.by_category.get("Sam's Club", 0),
        summary.big_box_total,
    ])
    writer.writerow([])

    # Section 8 — transactions
    writer.writerow(["Date", "Account", "Merchant", "Amount", "Category", "Notes"])
    for t in txns:
        writer.writerow([
            str(t.date),
            t.account.name,
            t.display_name,
            t.amount,
            t.category,
            t.notes or "",
        ])

    csv_bytes = b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")
    filename = f"finhub_{body.year}-{body.month:02d}.csv"

    from fastapi.responses import Response
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ═══════════════════════════════════════════════════════════════════════════════
# CATEGORY RULES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/settings/category-rules", response_model=list[UserCategoryRuleOut])
def get_category_rules(db: Session = Depends(get_db)):
    return db.query(UserCategoryRule).order_by(UserCategoryRule.created_at.desc()).all()


@app.delete("/api/settings/category-rules/{rule_id}")
def delete_category_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.query(UserCategoryRule).filter(UserCategoryRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()
    return {"ok": True}


# ═══════════════════════════════════════════════════════════════════════════════
# CATEGORIES LIST (for frontend dropdowns)
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/api/categories")
def get_categories():
    return CATEGORIES
