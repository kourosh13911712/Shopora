from dataclasses import dataclass
from sqlalchemy.orm import Session

from src.shopora.db.models import AccountingEntry, ActivityLog, SaleInvoice, User


@dataclass
class FinancialSummary:
    sales_total: float
    other_income_total: float
    expense_total: float
    gross_income: float
    net_profit: float
    cash_sales: float
    card_sales: float
    transfer_sales: float
    invoice_count: int
    entry_count: int


def create_accounting_entry(
    db: Session,
    *,
    actor: User,
    entry_type: str,
    category: str | None,
    payment_method: str,
    amount: float,
    description: str,
    reference_code: str | None = None,
) -> AccountingEntry:
    """Create a manual EXPENSE or INCOME accounting entry and record an activity log."""
    clean_type = (entry_type or "").strip().upper()
    if clean_type not in {"EXPENSE", "INCOME"}:
        raise ValueError("نوع سند مالی نامعتبر است (باید هزینه یا درآمد باشد).")

    if payment_method not in {"CASH", "CARD", "TRANSFER"}:
        raise ValueError("روش پرداخت نامعتبر است.")

    if float(amount) <= 0:
        raise ValueError("مبلغ سند مالی باید بزرگ‌تر از صفر باشد.")

    clean_desc = (description or "").strip()
    if not clean_desc:
        raise ValueError("شرح سند مالی الزامی است.")

    entry = AccountingEntry(
        entry_type=clean_type,
        category=category.strip() if category and category.strip() else "عمومی",
        payment_method=payment_method,
        amount=round(float(amount), 2),
        description=clean_desc,
        reference_code=reference_code.strip() if reference_code and reference_code.strip() else None,
        actor_id=actor.id,
    )
    db.add(entry)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="ACCOUNTING_ENTRY_CREATED",
            entity_type="accounting_entry",
            entity_id=str(entry.id),
            details=f"{clean_type} entry #{entry.id} ({entry.category}): {entry.amount}",
        )
    )
    db.commit()
    db.refresh(entry)
    return entry


def get_financial_summary(db: Session) -> FinancialSummary:
    """Compute sales totals, expenses, other income, and net profit/loss."""
    invoices = db.query(SaleInvoice).all()
    entries = db.query(AccountingEntry).all()

    sales_total = round(sum(float(inv.total_amount) for inv in invoices), 2)
    cash_sales = round(
        sum(float(inv.total_amount) for inv in invoices if inv.payment_method == "CASH"), 2
    )
    card_sales = round(
        sum(float(inv.total_amount) for inv in invoices if inv.payment_method == "CARD"), 2
    )
    transfer_sales = round(
        sum(float(inv.total_amount) for inv in invoices if inv.payment_method == "TRANSFER"), 2
    )

    other_income_total = round(
        sum(float(e.amount) for e in entries if e.entry_type == "INCOME"), 2
    )
    expense_total = round(
        sum(float(e.amount) for e in entries if e.entry_type == "EXPENSE"), 2
    )

    gross_income = round(sales_total + other_income_total, 2)
    net_profit = round(gross_income - expense_total, 2)

    return FinancialSummary(
        sales_total=sales_total,
        other_income_total=other_income_total,
        expense_total=expense_total,
        gross_income=gross_income,
        net_profit=net_profit,
        cash_sales=cash_sales,
        card_sales=card_sales,
        transfer_sales=transfer_sales,
        invoice_count=len(invoices),
        entry_count=len(entries),
    )