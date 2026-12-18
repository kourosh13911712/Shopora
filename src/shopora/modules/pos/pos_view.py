from __future__ import annotations

import time
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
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
from src.shopora.modules.inventory.service import find_product_by_barcode_or_sku
from src.shopora.modules.pos.service import create_sale_invoice


PAYMENT_LABELS = {
    "CARD": "کارتخوان",
    "CASH": "نقدی",
    "TRANSFER": "کارت‌به‌کارت",
}


def _get_store_currency() -> str:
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
    if currency == "RIAL":
        scaled = float(value) * 10.0
        return f"{_format_number_clean(scaled)} ریال"
    return f"{_format_number_clean(float(value))} تومان"


class _BarcodeScannerFilter(QObject):
    """Captures rapid keystrokes from HID/USB barcode scanners ending with Enter/Return."""

    def __init__(self, target_input: QLineEdit, on_scanned_enter) -> None:
        super().__init__(target_input)
        self.target_input = target_input
        self.on_scanned_enter = on_scanned_enter
        self._buffer: str = ""
        self._last_key_time: float = 0.0
        self._fast_stroke_count: int = 0

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        parent_tab = self.parent().parent() if self.parent() else None
        if isinstance(parent_tab, QWidget) and not parent_tab.isVisible():
            return False
        key = event.key()
        text = event.text()
        now = time.monotonic()
        focus_widget = QApplication.focusWidget()
        if focus_widget is self.target_input:
            return False
        in_other_text_input = isinstance(focus_widget, (QLineEdit,)) and focus_widget is not self.target_input
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._buffer and (self._fast_stroke_count >= 2 or not in_other_text_input):
                scanned = self._buffer.strip()
                self._reset()
                if scanned:
                    self.target_input.setText(scanned)
                    self.on_scanned_enter()
                    return True
            self._reset()
            return False
        if text and text.isprintable() and not event.modifiers() & (
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
        ):
            delta = now - self._last_key_time if self._last_key_time else 999.0
            self._last_key_time = now
            if delta <= 0.06:
                self._buffer += text
                self._fast_stroke_count += 1
            else:
                self._buffer = text
                self._fast_stroke_count = 0
        return False

    def _reset(self) -> None:
        self._buffer = ""
        self._last_key_time = 0.0
        self._fast_stroke_count = 0


class PosCheckoutTab(QWidget):
    """RTL Point-of-Sale checkout tab with barcode scanner support, cart, stock deduction, and sales history."""

    def __init__(self, current_user: User) -> None:
        super().__init__()
        self.current_user = current_user
        self.currency = _get_store_currency()
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.cart: dict[int, dict] = {}
        self._products_cache: dict[int, Product] = {}
        self._invoice_ids_by_row: list[int] = []
        self._updating_cart_table: bool = False

        root = QVBoxLayout(self)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        top_row.addWidget(self._build_add_item_box(), stretch=1)
        top_row.addWidget(self._build_checkout_box(), stretch=1)
        root.addLayout(top_row)

        root.addWidget(QLabel("اقلام سبد خرید فعلی (برای تغییر تعداد، ستون تعداد را ویرایش کنید یا از دکمه استفاده کنید):"))
        self.cart_table = QTableWidget(0, 6)
        self.cart_table.setHorizontalHeaderLabels(
            ["شناسه کالا", "بارکد", "نام کالا", "تعداد", "قیمت واحد", "جمع ردیف"]
        )
        self.cart_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cart_table.cellChanged.connect(self._on_cart_cell_changed)
        root.addWidget(self.cart_table, stretch=1)

        cart_actions = QHBoxLayout()
        self.cart_qty_spin = QSpinBox()
        self.cart_qty_spin.setRange(1, 100_000)
        self.cart_qty_spin.setValue(1)

        apply_qty_btn = QPushButton("اعمال تعداد برای ردیف انتخاب‌شده")
        apply_qty_btn.clicked.connect(self._apply_qty_to_selected_cart_row)

        remove_btn = QPushButton("حذف ردیف انتخاب‌شده از سبد")
        remove_btn.clicked.connect(self._remove_selected_cart_row)

        clear_btn = QPushButton("خالی کردن سبد")
        clear_btn.clicked.connect(self._clear_cart)

        refresh_prod_btn = QPushButton("به‌روزرسانی لیست کالا و فاکتورها")
        refresh_prod_btn.clicked.connect(self._reload_data)

        cart_actions.addWidget(QLabel("تعداد جدید:"))
        cart_actions.addWidget(self.cart_qty_spin)
        cart_actions.addWidget(apply_qty_btn)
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

        self.invoice_items_table = QTableWidget(0, 5)
        self.invoice_items_table.setHorizontalHeaderLabels(
            ["بارکد", "نام کالا", "تعداد", "قیمت واحد", "جمع ردیف"]
        )
        self.invoice_items_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        root.addWidget(self.invoice_items_table, stretch=1)

        self._scanner_filter = _BarcodeScannerFilter(self.barcode_input, self._on_barcode_entered)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._scanner_filter)

        self._reload_data()
        self.barcode_input.setFocus()

    def _build_add_item_box(self) -> QGroupBox:
        box = QGroupBox("اسکن بارکد و افزودن کالا به سبد خرید")
        form = QFormLayout(box)

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("بارکد را اسکن کنید یا کد/بارکد را بزنید و Enter فشار دهید")
        self.barcode_input.returnPressed.connect(self._on_barcode_entered)

        self.auto_add_on_scan = QCheckBox("افزودن خودکار به سبد با اسکن / Enter")
        self.auto_add_on_scan.setChecked(True)

        self.product_combo = QComboBox()
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 100_000)
        self.qty_spin.setValue(1)

        self.scan_status_label = QLabel("آماده دریافت بارکد از دستگاه بارکدخوان یا صفحه‌کلید")
        self.scan_status_label.setStyleSheet("color: #2e7d32;")

        add_btn = QPushButton("افزودن به سبد")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self._add_product_to_cart)

        form.addRow("بارکد / کد کالا:", self.barcode_input)
        form.addRow("", self.auto_add_on_scan)
        form.addRow("انتخاب کالا:", self.product_combo)
        form.addRow("تعداد:", self.qty_spin)
        form.addRow("وضعیت اسکن:", self.scan_status_label)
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

    def _on_barcode_entered(self) -> None:
        raw_code = self.barcode_input.text().strip()
        if not raw_code:
            return
        db = SessionLocal()
        try:
            product = find_product_by_barcode_or_sku(db, raw_code, only_active=True)
        finally:
            db.close()
        if product is None:
            self.scan_status_label.setText(f"کالایی با بارکد/کد «{raw_code}» یافت نشد.")
            self.scan_status_label.setStyleSheet("color: #c62828; font-weight: bold;")
            self.barcode_input.selectAll()
            self.barcode_input.setFocus()
            QMessageBox.warning(
                self,
                "کالا یافت نشد",
                f"کالای فعالی با بارکد یا کد «{raw_code}» پیدا نشد.",
            )
            return
        self._products_cache[product.id] = product
        idx = self.product_combo.findData(product.id)
        if idx >= 0:
            self.product_combo.setCurrentIndex(idx)
        self.scan_status_label.setText(f"یافت شد: {product.name} ({product.barcode or product.sku})")
        self.scan_status_label.setStyleSheet("color: #1565c0; font-weight: bold;")
        if self.auto_add_on_scan.isChecked():
            added = self._add_product_to_cart(product_override=product, show_missing_warning=False)
            if added:
                self.barcode_input.clear()
        self.barcode_input.setFocus()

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
                barcode_part = f" | بارکد: {p.barcode}" if p.barcode else ""
                label = (
                    f"{p.name} ({p.sku}{barcode_part}) — موجودی: {p.stock_qty} — "
                    f"قیمت: {_fmt_currency(p.sale_price, self.currency)}"
                )
                self.product_combo.addItem(label, p.id)
        finally:
            db.close()

    def _add_product_to_cart(
        self,
        *,
        product_override: Product | None = None,
        show_missing_warning: bool = True,
    ) -> bool:
        if product_override is not None:
            product = product_override
        else:
            product_id = self.product_combo.currentData()
            if product_id is None:
                if show_missing_warning:
                    QMessageBox.warning(self, "انتخاب کالا", "کالای فعالی برای فروش موجود نیست.")
                return False
            product = self._products_cache.get(int(product_id))
            if product is None:
                if show_missing_warning:
                    QMessageBox.warning(self, "خطا", "اطلاعات کالا یافت نشد.")
                return False
        add_qty = int(self.qty_spin.value())
        current_in_cart = self.cart.get(product.id, {}).get("qty", 0)
        new_total_qty = current_in_cart + add_qty
        if new_total_qty > product.stock_qty:
            QMessageBox.warning(
                self,
                "موجودی ناکافی",
                f"موجودی «{product.name}» تنها {product.stock_qty} {product.unit} است.",
            )
            return False
        self.cart[product.id] = {
            "product_id": product.id,
            "sku": product.sku,
            "barcode": product.barcode,
            "name": product.name,
            "unit_price": float(product.sale_price),
            "qty": new_total_qty,
        }
        self.qty_spin.setValue(1)
        self._refresh_cart_table()
        return True

    def _set_cart_item_qty(self, product_id: int, new_qty: int) -> None:
        if product_id not in self.cart:
            return
        if new_qty <= 0:
            self.cart.pop(product_id, None)
            self._refresh_cart_table()
            return
        product = self._products_cache.get(product_id)
        if product is not None and new_qty > product.stock_qty:
            QMessageBox.warning(
                self,
                "موجودی ناکافی",
                f"موجودی «{product.name}» تنها {product.stock_qty} {product.unit} است.",
            )
            self._refresh_cart_table()
            return
        self.cart[product_id]["qty"] = int(new_qty)
        self._refresh_cart_table()

    def _on_cart_cell_changed(self, row: int, column: int) -> None:
        if self._updating_cart_table or column != 3:
            return
        id_item = self.cart_table.item(row, 0)
        qty_item = self.cart_table.item(row, 3)
        if not id_item or not qty_item:
            return
        try:
            product_id = int(id_item.text())
            new_qty = int(qty_item.text().strip())
        except ValueError:
            self._refresh_cart_table()
            return
        self._set_cart_item_qty(product_id, new_qty)

    def _apply_qty_to_selected_cart_row(self) -> None:
        row = self.cart_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "انتخاب ردیف", "لطفاً ابتدا یک ردیف از سبد خرید انتخاب کنید.")
            return
        id_item = self.cart_table.item(row, 0)
        if not id_item:
            return
        self._set_cart_item_qty(int(id_item.text()), int(self.cart_qty_spin.value()))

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
        self._updating_cart_table = True
        try:
            items = list(self.cart.values())
            self.cart_table.setRowCount(len(items))
            for r_idx, item in enumerate(items):
                line_total = item["unit_price"] * item["qty"]
                vals = [
                    str(item["product_id"]),
                    item.get("barcode") or "—",
                    item["name"],
                    str(item["qty"]),
                    _fmt_currency(item["unit_price"], self.currency),
                    _fmt_currency(line_total, self.currency),
                ]
                for c_idx, v in enumerate(vals):
                    cell = QTableWidgetItem(v)
                    if c_idx != 3:
                        cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.cart_table.setItem(r_idx, c_idx, cell)
        finally:
            self._updating_cart_table = False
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
        self.scan_status_label.setText("فاکتور ثبت شد؛ آماده اسکن بارکد بعدی")
        self.scan_status_label.setStyleSheet("color: #2e7d32;")
        self._reload_data()
        self.barcode_input.setFocus()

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
            self.invoice_items_label.setText("جزئیات اقلام فاکتور انتخاب‌شده: هیچ فاکتوری ثبت نشده است")
            self.invoice_items_table.setRowCount(0)
            return
        self._load_invoice_items(self._invoice_ids_by_row[row])

    def _load_invoice_items(self, invoice_id: int) -> None:
        db = SessionLocal()
        try:
            invoice = db.query(SaleInvoice).filter(SaleInvoice.id == invoice_id).first()
            rows = (
                db.query(SaleInvoiceItem, Product.name, Product.barcode)
                .outerjoin(Product, SaleInvoiceItem.product_id == Product.id)
                .filter(SaleInvoiceItem.invoice_id == invoice_id)
                .order_by(SaleInvoiceItem.id.asc())
                .all()
            )
            inv_num = invoice.invoice_number if invoice else f"#{invoice_id}"
            self.invoice_items_label.setText(f"جزئیات اقلام فاکتور «{inv_num}» ({len(rows)} قلم):")
            self.invoice_items_table.setRowCount(len(rows))
            for r_idx, (item, prod_name, prod_barcode) in enumerate(rows):
                display_name = prod_name or f"کالای #{item.product_id}"
                vals = [
                    prod_barcode or "—",
                    display_name,
                    str(item.quantity),
                    _fmt_currency(item.unit_price, self.currency),
                    _fmt_currency(item.line_total, self.currency),
                ]
                for c_idx, v in enumerate(vals):
                    self.invoice_items_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()
