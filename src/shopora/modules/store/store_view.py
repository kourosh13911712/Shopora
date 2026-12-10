from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.shopora.db.models import User
from src.shopora.db.session import SessionLocal
from src.shopora.modules.setup.wizard_view import BranchCountControl
from src.shopora.modules.store.service import (
    get_primary_store,
    list_activity_logs,
    update_store_info,
)


class StoreManagementTab(QWidget):
    """Tab for viewing/updating store details and inspecting activity logs."""

    def __init__(self, current_user: User, on_store_updated=None) -> None:
        super().__init__()
        self.current_user = current_user
        self.on_store_updated = on_store_updated
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        box = QGroupBox("مشخصات فروشگاه")
        form = QFormLayout(box)

        self.name_input = QLineEdit()
        self.address_input = QTextEdit()
        self.address_input.setMaximumHeight(64)
        self.branch_count_input = BranchCountControl(minimum=1, maximum=500, value=1)
        self.website_email_input = QLineEdit()
        self.phone_input = QLineEdit()
        self.currency_combo = QComboBox()
        self.currency_combo.addItem("تومان (TOMAN)", "TOMAN")
        self.currency_combo.addItem("ریال (IRR)", "IRR")
        self.extra_info_input = QTextEdit()
        self.extra_info_input.setMaximumHeight(64)

        form.addRow("نام فروشگاه:", self.name_input)
        form.addRow("آدرس:", self.address_input)
        form.addRow("تعداد شعب:", self.branch_count_input)
        form.addRow("ایمیل یا وب‌سایت:", self.website_email_input)
        form.addRow("تلفن ثابت:", self.phone_input)
        form.addRow("واحد پول:", self.currency_combo)
        form.addRow("اطلاعات تکمیلی:", self.extra_info_input)

        save_btn = QPushButton("ذخیره تغییرات فروشگاه")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save_store)
        form.addRow("", save_btn)
        layout.addWidget(box)

        log_header = QHBoxLayout()
        refresh_logs_btn = QPushButton("به‌روزرسانی گزارش فعالیت‌ها")
        refresh_logs_btn.clicked.connect(self._load_logs)
        log_header.addStretch()
        log_header.addWidget(refresh_logs_btn)
        layout.addLayout(log_header)

        self.logs_table = QTableWidget(0, 5)
        self.logs_table.setHorizontalHeaderLabels(
            ["شناسه", "کاربر", "اقدام", "موجودیت", "جزئیات"]
        )
        layout.addWidget(self.logs_table, stretch=1)

        self._load_store_data()
        self._load_logs()

    def _load_store_data(self) -> None:
        db = SessionLocal()
        try:
            store = get_primary_store(db)
            if store is None:
                return
            self.name_input.setText(store.name)
            self.address_input.setPlainText(store.address)
            self.branch_count_input.setValue(store.branch_count)
            self.website_email_input.setText(store.website_or_email or "")
            self.phone_input.setText(store.phone)
            idx = self.currency_combo.findData(store.currency)
            if idx >= 0:
                self.currency_combo.setCurrentIndex(idx)
            self.extra_info_input.setPlainText(store.extra_info or "")
        finally:
            db.close()

    def _save_store(self) -> None:
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            updated = update_store_info(
                db,
                actor=actor,
                name=self.name_input.text(),
                address=self.address_input.toPlainText(),
                branch_count=self.branch_count_input.value(),
                website_or_email=self.website_email_input.text(),
                phone=self.phone_input.text(),
                extra_info=self.extra_info_input.toPlainText(),
                currency=self.currency_combo.currentData(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ذخیره فروشگاه", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "ذخیره موفق", "اطلاعات فروشگاه با موفقیت به‌روزرسانی شد.")
        if callable(self.on_store_updated):
            self.on_store_updated(updated.name)
        self._load_logs()

    def _load_logs(self) -> None:
        db = SessionLocal()
        try:
            logs = list_activity_logs(db, limit=100)
            self.logs_table.setRowCount(len(logs))
            for r_idx, (log, username) in enumerate(logs):
                vals = [
                    str(log.id),
                    username,
                    log.action,
                    f"{log.entity_type} ({log.entity_id or '—'})",
                    log.details or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.logs_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()