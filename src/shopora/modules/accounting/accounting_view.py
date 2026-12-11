from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.shopora.db.models import AccountingEntry, Store, User
from src.shopora.db.session import SessionLocal
from src.shopora.modules.accounting.service import (
    create_accounting_entry,
    get_financial_summary,
)


ENTRY_TYPE_LABELS = {
    "EXPENSE": "هزینه",
    "INCOME": "درآمد متفرقه",
}

PAYMENT_LABELS = {
    "CARD": "کارتخوان",
    "CASH": "نقدی",
    "TRANSFER": "کارت‌به‌کارت",
}


def _get_store_currency() -> str:
    """Fetch configured store currency ('TOMAN' or 'RIAL'), defaulting to 'TOMAN'."""
    db = SessionLocal()
    try:
        store = db.query(Store).order_by(Store.id.asc()).first()
        if store and store.currency:
            curr = store.currency.strip().upper()
            if curr in {"RIAL", "IRR", "ریال"}:
                return "RIAL"
        return "TOMAN"
    finally:
        db.close()


def _format_number_clean(value: float) -> str:
    if float(value).is_integer():
        return f"{int(round(value)):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _fmt_currency(value: float, currency: str) -> str:
    """Format money according to store currency: TOMAN as-is, RIAL multiplied by 10."""
    if currency == "RIAL":
        scaled = float(value) * 10.0
        return f"{_format_number_clean(scaled)} ریال"
    return f"{_format_number_clean(float(value))} تومان"


class AccountingManagementTab(QWidget):
    """RTL accounting tab with financial summary, expense/income entry, filter/search, and ledger table."""

    def __init__(self, current_user: User) -> None:
        super().__init__()
        self.current_user = current_user
        self.currency = _get_store_currency()
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        root = QVBoxLayout(self)
        root.setSpacing(12)

        top_bar = QHBoxLayout()
        self.summary_card = QLabel()
        self.summary_card.setObjectName("HeaderBar")
        refresh_btn = QPushButton("به‌روزرسانی گزارش مالی")
        refresh_btn.clicked.connect(self._reload_all)
        top_bar.addWidget(self.summary_card, stretch=1)
        top_bar.addWidget(refresh_btn)
        root.addLayout(top_bar)

        self.breakdown_label = QLabel()
        self.breakdown_label.setStyleSheet("font-weight: bold;")
        root.addWidget(self.breakdown_label)

        root.addWidget(self._build_entry_box())

        # نوار فیلتر نوع سند و جستجو بالای جدول اسناد مالی
        filter_bar = QHBoxLayout()
        filter_bar.addWidget(QLabel("دفتر ثبت هزینه‌ها و درآمدهای متفرقه:"))
        filter_bar.addStretch()

        self.filter_type_combo = QComboBox()
        self.filter_type_combo.addItem("همه اسناد", "ALL")
        self.filter_type_combo.addItem("فقط هزینه‌ها", "EXPENSE")
        self.filter_type_combo.addItem("فقط درآمدهای متفرقه", "INCOME")
        self.filter_type_combo.currentIndexChanged.connect(self._load_entries_table)

        self.filter_search_input = QLineEdit()
        self.filter_search_input.setPlaceholderText("جستجو در دسته‌بندی، کد مرجع یا شرح...")
        self.filter_search_input.textChanged.connect(self._load_entries_table)

        clear_filter_btn = QPushButton("پاک کردن فیلتر")
        clear_filter_btn.clicked.connect(self._clear_filters)

        filter_bar.addWidget(QLabel("نوع سند:"))
        filter_bar.addWidget(self.filter_type_combo)
        filter_bar.addWidget(self.filter_search_input)
        filter_bar.addWidget(clear_filter_btn)
        root.addLayout(filter_bar)

        # جدول اسناد مالی
        self.entries_table = QTableWidget(0, 7)
        self.entries_table.setHorizontalHeaderLabels(
            ["شناسه", "نوع سند", "دسته‌بندی", "روش پرداخت", "مبلغ", "کد مرجع", "شرح"]
        )
        self.entries_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        root.addWidget(self.entries_table, stretch=1)

        self._reload_all()

    def _build_entry_box(self) -> QGroupBox:
        box = QGroupBox("ثبت سند هزینه یا درآمد جدید")
        form = QFormLayout(box)

        self.entry_type_combo = QComboBox()
        self.entry_type_combo.addItem("هزینه", "EXPENSE")
        self.entry_type_combo.addItem("درآمد متفرقه", "INCOME")

        self.category_input = QLineEdit("عمومی")
        self.category_input.setPlaceholderText("مثال: اجاره، حقوق، حمل‌ونقل، قبوض")

        self.payment_combo = QComboBox()
        self.payment_combo.addItem("کارتخوان", "CARD")
        self.payment_combo.addItem("نقدی", "CASH")
        self.payment_combo.addItem("کارت‌به‌کارت", "TRANSFER")

        self.amount_spin = QSpinBox()
        self.amount_spin.setRange(0, 2_000_000_000)
        self.amount_spin.setSingleStep(1000)

        self.ref_input = QLineEdit()
        self.ref_input.setPlaceholderText("شماره رسید یا مرجع (اختیاری)")

        self.desc_input = QLineEdit()
        self.desc_input.setPlaceholderText("شرح سند مالی (اجباری)")

        submit_btn = QPushButton("ثبت سند مالی")
        submit_btn.setObjectName("PrimaryButton")
        submit_btn.clicked.connect(self._submit_entry)

        form.addRow("نوع سند:", self.entry_type_combo)
        form.addRow("دسته‌بندی:", self.category_input)
        form.addRow("روش پرداخت:", self.payment_combo)
        form.addRow("مبلغ:", self.amount_spin)
        form.addRow("کد مرجع:", self.ref_input)
        form.addRow("شرح:", self.desc_input)
        form.addRow("", submit_btn)
        return box

    def _clear_filters(self) -> None:
        self.filter_type_combo.setCurrentIndex(0)
        self.filter_search_input.clear()

    def _submit_entry(self) -> None:
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            entry = create_accounting_entry(
                db,
                actor=actor,
                entry_type=self.entry_type_combo.currentData(),
                category=self.category_input.text(),
                payment_method=self.payment_combo.currentData(),
                amount=float(self.amount_spin.value()),
                description=self.desc_input.text(),
                reference_code=self.ref_input.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت سند مالی", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "ثبت موفق",
            f"سند #{entry.id} به مبلغ {_fmt_currency(entry.amount, self.currency)} ثبت شد.",
        )
        self.amount_spin.setValue(0)
        self.ref_input.clear()
        self.desc_input.clear()
        self._reload_all()

    def _reload_all(self) -> None:
        self.currency = _get_store_currency()
        self._load_summary()
        self._load_entries_table()

    def _load_summary(self) -> None:
        db = SessionLocal()
        try:
            summary = get_financial_summary(db)
        finally:
            db.close()

        profit_label = "سود خالص" if summary.net_profit >= 0 else "زیان خالص"
        self.summary_card.setText(
            f"فروش کل ({summary.invoice_count} فاکتور): {_fmt_currency(summary.sales_total, self.currency)}   |   "
            f"سایر درآمدها: {_fmt_currency(summary.other_income_total, self.currency)}   |   "
            f"هزینه‌ها: {_fmt_currency(summary.expense_total, self.currency)}   |   "
            f"{profit_label}: {_fmt_currency(summary.net_profit, self.currency)}"
        )
        self.breakdown_label.setText(
            f"تفکیک فروش بر اساس پرداخت — کارتخوان: {_fmt_currency(summary.card_sales, self.currency)}   |   "
            f"نقدی: {_fmt_currency(summary.cash_sales, self.currency)}   |   "
            f"کارت‌به‌کارت: {_fmt_currency(summary.transfer_sales, self.currency)}"
        )

    def _load_entries_table(self) -> None:
        db = SessionLocal()
        try:
            entries = db.query(AccountingEntry).order_by(AccountingEntry.id.desc()).limit(200).all()

            selected_type = self.filter_type_combo.currentData()
            if selected_type in {"EXPENSE", "INCOME"}:
                entries = [e for e in entries if e.entry_type == selected_type]

            query_text = self.filter_search_input.text().strip().lower()
            if query_text:
                entries = [
                    e
                    for e in entries
                    if query_text in (e.category or "").lower()
                    or query_text in (e.description or "").lower()
                    or query_text in (e.reference_code or "").lower()
                ]

            self.entries_table.setRowCount(len(entries))
            for r_idx, e in enumerate(entries):
                vals = [
                    str(e.id),
                    ENTRY_TYPE_LABELS.get(e.entry_type, e.entry_type),
                    e.category,
                    PAYMENT_LABELS.get(e.payment_method, e.payment_method),
                    _fmt_currency(e.amount, self.currency),
                    e.reference_code or "—",
                    e.description,
                ]
                for c_idx, v in enumerate(vals):
                    self.entries_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()