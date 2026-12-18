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

from src.shopora.db.models import Product, StockMovement, User
from src.shopora.db.session import SessionLocal
from src.shopora.modules.inventory.service import (
    create_product,
    record_stock_movement,
    update_product_info,
)


MOVEMENT_LABELS = {
    "IN": "ورود به انبار",
    "OUT": "خروج از انبار",
    "ADJUST": "اصلاح موجودی",
}


def _fmt_clean(value: float) -> str:
    if float(value).is_integer():
        return f"{int(round(value)):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


class InventoryManagementTab(QWidget):
    """RTL inventory and product catalog management tab."""

    def __init__(self, current_user: User) -> None:
        super().__init__()
        self.current_user = current_user
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        top_row.addWidget(self._build_create_product_box(), stretch=1)
        top_row.addWidget(self._build_movement_box(), stretch=1)
        root.addLayout(top_row)

        summary_bar = QHBoxLayout()
        self.summary_label = QLabel()
        refresh_btn = QPushButton("به‌روزرسانی انبار و حرکات")
        refresh_btn.setFixedHeight(30)
        refresh_btn.clicked.connect(self._reload_all)
        summary_bar.addWidget(self.summary_label)
        summary_bar.addStretch()
        summary_bar.addWidget(refresh_btn)
        root.addLayout(summary_bar)

        search_bar = QHBoxLayout()
        search_label = QLabel("جستجوی کالا:")
        self.search_input = QLineEdit()
        self.search_input.setFixedHeight(30)
        self.search_input.setPlaceholderText("جستجو بر اساس نام کالا یا کد (SKU)...")
        self.search_input.textChanged.connect(self._load_products)
        clear_search_btn = QPushButton("پاک کردن جستجو")
        clear_search_btn.setFixedHeight(30)
        clear_search_btn.clicked.connect(self.search_input.clear)
        search_bar.addWidget(search_label)
        search_bar.addWidget(self.search_input, stretch=1)
        search_bar.addWidget(clear_search_btn)
        root.addLayout(search_bar)

        self.products_table = QTableWidget(0, 11)
        self.products_table.setHorizontalHeaderLabels(
            [
                "شناسه",
                "کد کالا",
                "نام کالا",
                "دسته‌بندی",
                "واحد",
                "قیمت خرید",
                "قیمت فروش",
                "موجودی",
                "حداقل موجودی",
                "وضعیت موجودی",
            ]
        )
        self.products_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.products_table.currentCellChanged.connect(self._on_product_row_selected)
        root.addWidget(self.products_table, stretch=1)

        root.addWidget(QLabel("تاریخچه آخرین حرکات انبار:"))
        self.movements_table = QTableWidget(0, 7)
        self.movements_table.setHorizontalHeaderLabels(
            ["شناسه", "کالا", "نوع حرکت", "تغییر", "قبل", "بعد", "توضیح"]
        )
        root.addWidget(self.movements_table, stretch=1)

        self._reload_all()

    def _style_input(self, widget: QWidget) -> QWidget:
        widget.setFixedHeight(30)
        return widget

    def _build_create_product_box(self) -> QGroupBox:
        box = QGroupBox("ثبت کالای جدید")
        form = QFormLayout(box)
        form.setVerticalSpacing(6)
        form.setHorizontalSpacing(10)

        self.p_sku = self._style_input(QLineEdit())
        self.p_sku.setPlaceholderText("مثال: PRD-101")
        self.p_barcode = self._style_input(QLineEdit())
        self.p_barcode.setPlaceholderText("???? ?? ???? ???? ????? (???????)")
        self.p_name = self._style_input(QLineEdit())
        self.p_name.setPlaceholderText("نام کالا")
        self.p_category = self._style_input(QLineEdit("عمومی"))
        self.p_unit = self._style_input(QLineEdit("عدد"))

        self.p_cost = self._style_input(QSpinBox())
        self.p_cost.setRange(0, 2_000_000_000)
        self.p_cost.setSingleStep(1000)

        self.p_sale = self._style_input(QSpinBox())
        self.p_sale.setRange(0, 2_000_000_000)
        self.p_sale.setSingleStep(1000)

        self.p_stock = self._style_input(QSpinBox())
        self.p_stock.setRange(0, 1_000_000)

        self.p_min_stock = self._style_input(QSpinBox())
        self.p_min_stock.setRange(0, 1_000_000)
        self.p_min_stock.setValue(5)

        form.addRow("کد / بارکد کالا:", self.p_sku)
        form.addRow("نام کالا:", self.p_name)
        form.addRow("دسته‌بندی:", self.p_category)
        form.addRow("واحد:", self.p_unit)
        form.addRow("قیمت خرید:", self.p_cost)
        form.addRow("قیمت فروش:", self.p_sale)
        form.addRow("موجودی اولیه:", self.p_stock)
        form.addRow("حداقل موجودی هشدار:", self.p_min_stock)

        btn = QPushButton("ثبت کالا")
        btn.setObjectName("PrimaryButton")
        btn.setFixedHeight(32)
        btn.clicked.connect(self._create_product)
        form.addRow("", btn)
        return box

    def _build_movement_box(self) -> QGroupBox:
        box = QGroupBox("ثبت حرکت انبار / ویرایش قیمت و حداقل موجودی")
        form = QFormLayout(box)
        form.setVerticalSpacing(6)
        form.setHorizontalSpacing(10)

        self.selected_product_label = QLabel("هیچ کالایی انتخاب نشده است")
        self.selected_product_id: int | None = None

        self.m_type = self._style_input(QComboBox())
        self.m_type.addItem("ورود به انبار", "IN")
        self.m_type.addItem("خروج از انبار", "OUT")
        self.m_type.addItem("اصلاح موجودی (تعیین موجودی واقعی)", "ADJUST")

        self.m_qty = self._style_input(QSpinBox())
        self.m_qty.setRange(0, 1_000_000)
        self.m_qty.setValue(1)

        self.m_note = self._style_input(QLineEdit())
        self.m_note.setPlaceholderText("شماره فاکتور یا دلیل حرکت انبار")

        move_btn = QPushButton("ثبت حرکت انبار")
        move_btn.setObjectName("SuccessButton")
        move_btn.setFixedHeight(32)
        move_btn.clicked.connect(self._record_movement)

        self.edit_barcode = self._style_input(QLineEdit())
        self.edit_barcode.setPlaceholderText("????? ????? ??????????")

        self.edit_sale_price = self._style_input(QSpinBox())
        self.edit_sale_price.setRange(0, 2_000_000_000)
        self.edit_sale_price.setSingleStep(1000)

        self.edit_min_stock = self._style_input(QSpinBox())
        self.edit_min_stock.setRange(0, 1_000_000)

        update_price_btn = QPushButton("ذخیره قیمت فروش و حداقل موجودی")
        update_price_btn.setFixedHeight(32)
        update_price_btn.clicked.connect(self._update_selected_product)

        form.addRow("کالای انتخاب‌شده:", self.selected_product_label)
        form.addRow("نوع حرکت:", self.m_type)
        form.addRow("مقدار:", self.m_qty)
        form.addRow("توضیح / مرجع:", self.m_note)
        form.addRow("", move_btn)
        form.addRow("قیمت فروش جدید:", self.edit_sale_price)
        form.addRow("حداقل موجودی جدید:", self.edit_min_stock)
        form.addRow("", update_price_btn)
        return box

    def _on_product_row_selected(self, row: int, _col: int, _prev_row: int, _prev_col: int) -> None:
        if row < 0:
            self.selected_product_id = None
            self.selected_product_label.setText("هیچ کالایی انتخاب نشده است")
            return
        id_item = self.products_table.item(row, 0)
        sku_item = self.products_table.item(row, 1)
        barcode_item = self.products_table.item(row, 2)
        name_item = self.products_table.item(row, 3)
        sale_item = self.products_table.item(row, 7)
        min_item = self.products_table.item(row, 9)
        if not id_item:
            return
        self.selected_product_id = int(id_item.text())
        sku_txt = sku_item.text() if sku_item else ""
        name_txt = name_item.text() if name_item else ""
        self.selected_product_label.setText(f"{name_txt} ({sku_txt})")
        barcode_txt = barcode_item.text() if barcode_item else ""
        self.edit_barcode.setText("" if barcode_txt == "?" else barcode_txt)
        try:
            if sale_item:
                clean_sale = sale_item.text().replace(",", "").strip()
                self.edit_sale_price.setValue(int(float(clean_sale)))
        except ValueError:
            pass
        try:
            if min_item:
                clean_min = min_item.text().replace(",", "").strip()
                self.edit_min_stock.setValue(int(clean_min))
        except ValueError:
            pass

    def _create_product(self) -> None:
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            prod = create_product(
                db,
                actor=actor,
                sku=self.p_sku.text(),
                barcode=self.p_barcode.text(),
                name=self.p_name.text(),
                category=self.p_category.text(),
                unit=self.p_unit.text(),
                cost_price=float(self.p_cost.value()),
                sale_price=float(self.p_sale.value()),
                initial_stock=int(self.p_stock.value()),
                min_stock=int(self.p_min_stock.value()),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت کالا", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "ثبت موفق", f"کالای «{prod.name}» ({prod.sku}) ثبت شد.")
        self.p_sku.clear()
        self.p_barcode.clear()
        self.p_name.clear()
        self.p_cost.setValue(0)
        self.p_sale.setValue(0)
        self.p_stock.setValue(0)
        self._reload_all()

    def _record_movement(self) -> None:
        if self.selected_product_id is None:
            QMessageBox.warning(self, "انتخاب کالا", "لطفاً ابتدا یک کالا را از جدول انتخاب کنید.")
            return
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            record_stock_movement(
                db,
                actor=actor,
                product_id=self.selected_product_id,
                movement_type=self.m_type.currentData(),
                quantity=int(self.m_qty.value()),
                note=self.m_note.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت حرکت انبار", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "ثبت موفق", "حرکت انبار با موفقیت ثبت شد.")
        self.m_note.clear()
        self._reload_all()

    def _update_selected_product(self) -> None:
        if self.selected_product_id is None:
            QMessageBox.warning(self, "انتخاب کالا", "لطفاً ابتدا یک کالا را از جدول انتخاب کنید.")
            return
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            prod = db.query(Product).filter(Product.id == self.selected_product_id).first()
            if prod is None:
                raise ValueError("کالا یافت نشد.")
            updated = update_product_info(
                db,
                actor=actor,
                product_id=prod.id,
                name=prod.name,
                barcode=self.edit_barcode.text(),
                category=prod.category,
                unit=prod.unit,
                cost_price=prod.cost_price,
                sale_price=float(self.edit_sale_price.value()),
                min_stock=int(self.edit_min_stock.value()),
                is_active=prod.is_active,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ویرایش کالا", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "به‌روزرسانی موفق",
            f"قیمت فروش ({_fmt_clean(updated.sale_price)}) و حداقل موجودی هشدار ({updated.min_stock}) برای «{updated.name}» ذخیره شد.",
        )
        self._reload_all()

    def _reload_all(self) -> None:
        self._load_products()
        self._load_movements()

    def _load_products(self) -> None:
        db = SessionLocal()
        try:
            products = db.query(Product).order_by(Product.id.desc()).all()
            low_stock_count = sum(1 for p in products if p.stock_qty <= p.min_stock)
            self.summary_label.setText(
                f"تعداد کل کالاها: {len(products)}   |   کالاهای در حد/زیر حداقل موجودی: {low_stock_count}"
            )

            query_text = self.search_input.text().strip().lower()
            if query_text:
                products = [
                    p
                    for p in products
                    if query_text in (p.name or "").lower() or query_text in (p.sku or "").lower()
                    or query_text in (p.barcode or "").lower()
                ]

            self.products_table.setRowCount(len(products))
            for r_idx, p in enumerate(products):
                status_txt = (
                    "ناموجود"
                    if p.stock_qty <= 0
                    else ("کمبود موجودی" if p.stock_qty <= p.min_stock else "نرمال")
                )
                vals = [
                    str(p.id),
                    p.sku,
                    p.barcode or "?",
                    p.name,
                    p.category,
                    p.unit,
                    _fmt_clean(p.cost_price),
                    _fmt_clean(p.sale_price),
                    str(p.stock_qty),
                    str(p.min_stock),
                    status_txt,
                ]
                for c_idx, v in enumerate(vals):
                    self.products_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _load_movements(self) -> None:
        db = SessionLocal()
        try:
            movements = db.query(StockMovement).order_by(StockMovement.id.desc()).limit(50).all()
            products_by_id = {p.id: p.name for p in db.query(Product).all()}
            self.movements_table.setRowCount(len(movements))
            for r_idx, m in enumerate(movements):
                prod_name = products_by_id.get(m.product_id, f"#{m.product_id}")
                delta_str = f"+{m.quantity_delta}" if m.quantity_delta > 0 else str(m.quantity_delta)
                vals = [
                    str(m.id),
                    prod_name,
                    MOVEMENT_LABELS.get(m.movement_type, m.movement_type),
                    delta_str,
                    str(m.stock_before),
                    str(m.stock_after),
                    m.note or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.movements_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()