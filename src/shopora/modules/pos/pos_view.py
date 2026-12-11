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

from src.shopora.db.models import Product, SaleInvoice, SaleInvoiceItem, Store, User
from src.shopora.db.session import SessionLocal
from src.shopora.modules.pos.service import create_sale_invoice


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
    """Format price according to store currency: TOMAN as-is, RIAL multiplied by 10."""
    if currency == "RIAL":
        scaled = float(value) * 10.0
        return f"{_format_number_clean(scaled)} ریال"
    return f"{_format_number_clean(float(value))} تومان"


class PosCheckoutTab(QWidget):
    """RTL Point-of-Sale checkout tab with cart, stock deduction, sales history, and invoice item details."""

    def __init__(self, current_user: User) -> None:
        super().__init__()
        self.current_user = current_user
        self.currency = _get_store_currency()
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        # سبد خرید: {product_id: {"product_id": int, "name": str, "unit_price": float, "qty": int}}
        self.cart: dict[int, dict] = {}
        self._products_cache: dict[int, Product] = {}
        self._invoice_ids_by_row: list[int] = []

        root = QVBoxLayout(self)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        top_row.addWidget(self._build_add_item_box(), stretch=1)
        top_row.addWidget(self._build_checkout_box(), stretch=1)
        root.addLayout(top_row)

        root.addWidget(QLabel("اقلام سبد خرید فعلی:"))
        self.cart_table = QTableWidget(0, 5)
        self.cart_table.setHorizontalHeaderLabels(
            ["شناسه کالا", "نام کالا", "تعداد", "قیمت واحد", "جمع ردیف"]
        )
        self.cart_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        root.addWidget(self.cart_table, stretch=1)

        cart_actions = QHBoxLayout()
        remove_btn = QPushButton("حذف ردیف انتخاب‌شده از سبد")
        remove_btn.clicked.connect(self._remove_selected_cart_row)
        clear_btn = QPushButton("خالی کردن سبد")
        clear_btn.clicked.connect(self._clear_cart)
        refresh_prod_btn = QPushButton("به‌روزرسانی لیست کالا و فاکتورها")
        refresh_prod_btn.clicked.connect(self._reload_data)
        cart_actions.addWidget(remove_btn)
        cart_actions.addWidget(clear_btn)
        cart_actions.addStretch()
        cart_actions.addWidget(refresh_prod_btn)
        root.addLayout(cart_actions)

        root.addWidget(QLabel("آخرین فاکتورهای فروش ثبت‌شده (برای دیدن اقلام، روی یک فاکتور کلیک کنید):"))
        self.invoices_table = QTableWidget(0, 6)
        self.invoices_table.setHorizontalHeaderLabels(
            ["شماره فاکتور", "روش پرداخت", "جمع جزء", "تخفیف", "مبلغ نهایی", "توضیح"]
        )
        self.invoices_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.invoices_table.currentCellChanged.connect(self._on_invoice_selected)
        root.addWidget(self.invoices_table, stretch=1)

        self.invoice_items_label = QLabel("جزئیات اقلام فاکتور انتخاب‌شده: هیچ فاکتوری انتخاب نشده است")
        self.invoice_items_label.setStyleSheet("font-weight: bold;")
        root.addWidget(self.invoice_items_label)

        self.invoice_items_table = QTableWidget(0, 4)
        self.invoice_items_table.setHorizontalHeaderLabels(
            ["نام کالا", "تعداد", "قیمت واحد", "جمع ردیف"]
        )
        self.invoice_items_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        root.addWidget(self.invoice_items_table, stretch=1)

        self._reload_data()

    def _build_add_item_box(self) -> QGroupBox:
        box = QGroupBox("افزودن کالا به سبد خرید")
        form = QFormLayout(box)

        self.product_combo = QComboBox()
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100_000)
        self.qty_spin.setValue(1)

        add_btn = QPushButton("افزودن به سبد")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_product_to_cart)

        form.addRow("انتخاب کالا:", self.product_combo)
        form.addRow("تعداد:", self.qty_spin)
        form.addRow("", add_btn)
        return box

    def _build_checkout_box(self) -> QGroupBox:
        box = QGroupBox("تسویه و ثبت نهایی فاکتور")
        form = QFormLayout(box)

        self.payment_combo = QComboBox()
        self.payment_combo.addItem("کارتخوان", "CARD")
        self.payment_combo.addItem("نقدی", "CASH")
        self.payment_combo.addItem("کارت‌به‌کارت", "TRANSFER")

        self.discount_spin = QSpinBox()
        self.discount_spin.setRange(0, 2_000_000_000)
        self.discount_spin.setSingleStep(1000)
        self.discount_spin.valueChanged.connect(self._refresh_totals_label)

        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText("توضیح اختیاری فاکتور")

        self.totals_label = QLabel()
        self.totals_label.setStyleSheet("font-weight: bold;")

        checkout_btn = QPushButton("ثبت فاکتور و کسر از انبار")
        checkout_btn.setObjectName("SuccessButton")
        checkout_btn.clicked.connect(self._submit_invoice)

        form.addRow("روش پرداخت:", self.payment_combo)
        form.addRow("تخفیف:", self.discount_spin)
        form.addRow("توضیح:", self.note_input)
        form.addRow("مبالغ:", self.totals_label)
        form.addRow("", checkout_btn)
        self._refresh_totals_label()
        return box

    def _reload_data(self) -> None:
        self.currency = _get_store_currency()
        self._load_products_combo()
        self._refresh_cart_table()
        self._load_invoices_table()

    def _load_products_combo(self) -> None:
        db = SessionLocal()
        try:
            products = (
                db.query(Product)
                .filter(Product.is_active.is_(True))
                .order_by(Product.name.asc())
                .all()
            )
            self._products_cache = {p.id: p for p in products}
            self.product_combo.clear()
            for p in products:
                label = (
                    f"{p.name} ({p.sku}) — موجودی: {p.stock_qty} — "
                    f"قیمت: {_fmt_currency(p.sale_price, self.currency)}"
                )
                self.product_combo.addItem(label, p.id)
        finally:
            db.close()

    def _add_product_to_cart(self) -> None:
        product_id = self.product_combo.currentData()
        if product_id is None:
            QMessageBox.warning(self, "انتخاب کالا", "کالای فعالی برای فروش موجود نیست.")
            return

        product = self._products_cache.get(int(product_id))
        if product is None:
            QMessageBox.warning(self, "خطا", "اطلاعات کالا یافت نشد.")
            return

        add_qty = int(self.qty_spin.value())
        current_in_cart = self.cart.get(product.id, {}).get("qty", 0)
        new_total_qty = current_in_cart + add_qty

        if new_total_qty > product.stock_qty:
            QMessageBox.warning(
                self,
                "موجودی ناکافی",
                f"موجودی «{product.name}» تنها {product.stock_qty} {product.unit} است.",
            )
            return

        self.cart[product.id] = {
            "product_id": product.id,
            "name": product.name,
            "unit_price": float(product.sale_price),
            "qty": new_total_qty,
        }
        self.qty_spin.setValue(1)
        self._refresh_cart_table()

    def _remove_selected_cart_row(self) -> None:
        row = self.cart_table.currentRow()
        if row < 0:
            return
        id_item = self.cart_table.item(row, 0)
        if id_item:
            self.cart.pop(int(id_item.text()), None)
            self._refresh_cart_table()

    def _clear_cart(self) -> None:
        self.cart.clear()
        self._refresh_cart_table()

    def _compute_subtotal(self) -> float:
        return sum(item["unit_price"] * item["qty"] for item in self.cart.values())

    def _refresh_totals_label(self) -> None:
        subtotal = self._compute_subtotal()
        discount = float(self.discount_spin.value())
        payable = max(0.0, subtotal - discount)
        self.totals_label.setText(
            f"جمع جزء: {_fmt_currency(subtotal, self.currency)}   |   "
            f"تخفیف: {_fmt_currency(discount, self.currency)}   |   "
            f"قابل پرداخت: {_fmt_currency(payable, self.currency)}"
        )

    def _refresh_cart_table(self) -> None:
        items = list(self.cart.values())
        self.cart_table.setRowCount(len(items))
        for r_idx, item in enumerate(items):
            line_total = item["unit_price"] * item["qty"]
            vals = [
                str(item["product_id"]),
                item["name"],
                str(item["qty"]),
                _fmt_currency(item["unit_price"], self.currency),
                _fmt_currency(line_total, self.currency),
            ]
            for c_idx, v in enumerate(vals):
                self.cart_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        self._refresh_totals_label()

    def _submit_invoice(self) -> None:
        cart_pairs = [(pid, data["qty"]) for pid, data in self.cart.items()]
        db = SessionLocal()
        try:
            cashier = db.query(User).filter(User.id == self.current_user.id).first()
            invoice = create_sale_invoice(
                db,
                cashier=cashier,
                items=cart_pairs,
                payment_method=self.payment_combo.currentData(),
                discount_amount=float(self.discount_spin.value()),
                note=self.note_input.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت فاکتور", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "فاکتور ثبت شد",
            (
                f"فاکتور «{invoice.invoice_number}» به مبلغ "
                f"{_fmt_currency(invoice.total_amount, self.currency)} ثبت و موجودی انبار کسر شد."
            ),
        )
        self.cart.clear()
        self.discount_spin.setValue(0)
        self.note_input.clear()
        self._reload_data()

    def _load_invoices_table(self) -> None:
        db = SessionLocal()
        try:
            invoices = db.query(SaleInvoice).order_by(SaleInvoice.id.desc()).limit(50).all()
            self._invoice_ids_by_row = [inv.id for inv in invoices]
            self.invoices_table.setRowCount(len(invoices))
            for r_idx, inv in enumerate(invoices):
                vals = [
                    inv.invoice_number,
                    PAYMENT_LABELS.get(inv.payment_method, inv.payment_method),
                    _fmt_currency(inv.subtotal, self.currency),
                    _fmt_currency(inv.discount_amount, self.currency),
                    _fmt_currency(inv.total_amount, self.currency),
                    inv.note or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.invoices_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

        if self._invoice_ids_by_row:
            self.invoices_table.selectRow(0)
            self._load_invoice_items(self._invoice_ids_by_row[0])
        else:
            self.invoice_items_label.setText("جزئیات اقلام فاکتور انتخاب‌شده: هیچ فاکتوری ثبت نشده است")
            self.invoice_items_table.setRowCount(0)

    def _on_invoice_selected(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if row < 0 or row >= len(self._invoice_ids_by_row):
            self.invoice_items_label.setText("جزئیات اقلام فاکتور انتخاب‌شده: هیچ فاکتوری انتخاب نشده است")
            self.invoice_items_table.setRowCount(0)
            return
        self._load_invoice_items(self._invoice_ids_by_row[row])

    def _load_invoice_items(self, invoice_id: int) -> None:
        db = SessionLocal()
        try:
            invoice = db.query(SaleInvoice).filter(SaleInvoice.id == invoice_id).first()
            rows = (
                db.query(SaleInvoiceItem, Product.name)
                .outerjoin(Product, SaleInvoiceItem.product_id == Product.id)
                .filter(SaleInvoiceItem.invoice_id == invoice_id)
                .order_by(SaleInvoiceItem.id.asc())
                .all()
            )
            inv_num = invoice.invoice_number if invoice else f"#{invoice_id}"
            self.invoice_items_label.setText(f"جزئیات اقلام فاکتور «{inv_num}» ({len(rows)} قلم):")
            self.invoice_items_table.setRowCount(len(rows))
            for r_idx, (item, prod_name) in enumerate(rows):
                display_name = prod_name or f"کالای #{item.product_id}"
                vals = [
                    display_name,
                    str(item.quantity),
                    _fmt_currency(item.unit_price, self.currency),
                    _fmt_currency(item.line_total, self.currency),
                ]
                for c_idx, v in enumerate(vals):
                    self.invoice_items_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()