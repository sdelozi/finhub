"""
Auto-categorization engine for FinHub.

Uses ordered keyword rules with priority overrides. User-defined rules are
checked first, then the built-in keyword map. First match wins.
"""
from __future__ import annotations

from typing import Sequence

from sqlalchemy.orm import Session

from models import UserCategoryRule

# ── Categories ────────────────────────────────────────────────────────────────

CATEGORIES = [
    "Grocery",
    "Restaurants",
    "Retail",
    "Pharmacy",
    "Gas",
    "Utilities",
    "Rent",
    "Subscriptions",
    "Apple / iCloud",
    "Insurance",
    "Walmart",
    "Target",
    "Amazon",
    "Sam's Club",
    "Extra Income",
    "Internal Transfer",
    "Misc",
]

BIG_BOX_CATEGORIES = {"Walmart", "Target", "Amazon", "Sam's Club"}

# ── Keyword rules (order matters — evaluated top-to-bottom) ─────────────────

# Internal transfers must be checked first to avoid double-counting
KEYWORD_RULES: list[tuple[str, list[str]]] = [
    ("Internal Transfer", [
        "chase card", "discover card", "capital one payment", "citi payment",
        "apple card payment", "credit card payment", "payment thank you",
    ]),

    ("Apple / iCloud", [
        "apple.com/bill", "apple cash", "icloud", "apple care",
        "applecare", "apple subscription", "itunes",
    ]),

    ("Subscriptions", [
        "netflix", "hulu", "disney+", "hbo", "max ", "peacock",
        "paramount+", "spotify", "pandora", "tidal", "youtube premium",
        "amazon prime", "adobe", "microsoft 365", "office 365",
        "dropbox", "google one", "playstation plus", "xbox game pass",
        "nintendo", "crunchyroll", "twitch", "patreon", "duolingo",
        "audible", "kindle unlimited", "sirius xm", "apple tv+",
        "apple music", "apple arcade", "apple one", "discord",
    ]),

    ("Sam's Club", ["sam's club", "sams club"]),
    ("Walmart", ["walmart", "wal-mart"]),
    ("Target", ["target "]),  # trailing space to avoid "targeted"

    ("Insurance", [
        "geico", "state farm", "allstate", "progressive", "liberty mutual",
        "nationwide", "usaa", "lemonade", "renters insurance",
        "auto insurance", "car insurance", "insurance premium",
        "travelers", "farmers insurance", "american family",
        "hippo insurance", "toggle insurance", "sure renters",
    ]),

    ("Pharmacy", [
        "cvs", "walgreens", "rite aid", "pharmacy", "rxcrossroads",
        "express scripts", "rx ", "duane reade",
    ]),

    ("Grocery", [
        "aldi", "kroger", "schnucks", "ruler foods", "whole foods",
        "trader joe", "meijer", "publix", "sprouts", "jewel",
        "dominick", "fresh market", "grocery", "supermarket",
        "food lion", "harris teeter", "save a lot", "hyvee", "hy-vee",
    ]),

    ("Restaurants", [
        "mcdonald", "taco bell", "chick-fil-a", "chipotle", "subway",
        "starbucks", "dunkin", "doordash", "uber eats", "grubhub",
        "pizza", "burger", "wendy", "arby", "panera", "olive garden",
        "applebee", "red lobster", "buffalo wild wings", "domino",
        "papa john", "little caesars", "sonic", "dairy queen",
        "popeyes", "raising cane", "zaxby", "wingstop", "culver",
        "five guys", "shake shack", "panda express", "qdoba",
        "moe's", "jimmy john", "jersey mike", "firehouse subs",
        "instacart",
    ]),

    ("Gas", [
        "shell", "bp ", "exxon", "mobil", "chevron", "marathon",
        "sunoco", "circle k", "speedway", "quiktrip", "qt ",
        "casey's", "kwik trip", "pilot", "flying j", "loves",
        "wawa", "racetrac", "fuel", "gasoline", "conoco",
    ]),

    ("Utilities", [
        "ameren", "spire", "at&t", "verizon", "t-mobile", "xfinity",
        "comcast", "spectrum", "cox comm", "electric", "gas bill",
        "water bill", "internet", "utilities", "directv", "dish network",
        "comed", "nicor", "peoples energy",
    ]),

    ("Rent", [
        "rent", "apartment", "leasing", "property management",
        "realty", "housing", "landlord", "zillow rent",
    ]),

    ("Retail", [
        "macy", "kohl", "jcpenney", "nordstrom", "gap", "old navy",
        "h&m", "forever 21", "tj maxx", "marshalls", "ross", "burlington",
        "best buy", "homegoods", "bed bath", "michaels",
        "hobby lobby", "jo-ann", "dollar tree", "dollar general",
        "five below", "gaming", "steam", "gamestop", "ebay",
        "etsy", "chewy", "petco", "petsmart", "ulta", "sephora",
    ]),

    ("Amazon", ["amazon", "amzn"]),

    ("Extra Income", [
        "payroll", "direct deposit", "salary", "wages", "zelle from",
        "venmo from", "cashback", "cash back reward", "deposit from",
        "tax refund", "irs treas", "interest earned", "dividend",
        "reimbursement", "refund",
    ]),
]


def _match_keywords(text: str, keywords: list[str]) -> bool:
    for kw in keywords:
        if kw in text:
            return True
    return False


def categorize(
    display_name: str,
    raw_description: str,
    amount: float,
    account_type: str,
    db: Session | None = None,
) -> str:
    """
    Return the best-guess category for a transaction.
    Checks user rules first (if db is provided), then built-in keyword rules.
    """
    search_text = f"{display_name} {raw_description}".lower().strip()

    # 1. Apply user-defined rules first
    if db is not None:
        user_rules: Sequence[UserCategoryRule] = (
            db.query(UserCategoryRule).order_by(UserCategoryRule.id).all()
        )
        for rule in user_rules:
            if rule.merchant_pattern.lower() in search_text:
                return rule.category

    # 2. Built-in keyword rules
    for category, keywords in KEYWORD_RULES:
        # Extra Income: only for positive amounts on bank accounts
        if category == "Extra Income":
            if amount <= 0:
                continue
            # Positive amount on a credit card is a payment/credit, not income
            if account_type == "credit_card":
                continue

        # Internal Transfer: mainly for bank account outbound
        if category == "Internal Transfer":
            if account_type != "bank_account":
                continue

        if _match_keywords(search_text, keywords):
            return category

    # 3. Venmo/Zelle going OUT → Misc  (flagged for review)
    venmo_zelle_out = ["zelle to", "venmo to", "cashapp to"]
    for kw in venmo_zelle_out:
        if kw in search_text:
            return "Misc"

    return "Misc"


def categorize_batch(
    rows: list[dict],
    account_type: str,
    db: Session | None = None,
) -> list[dict]:
    """Categorize a batch of parsed rows in-place and return them."""
    for row in rows:
        row["category"] = categorize(
            display_name=row["display_name"],
            raw_description=row["raw_description"],
            amount=row["amount"],
            account_type=account_type,
            db=db,
        )
    return rows
