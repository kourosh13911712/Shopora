from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.shopora.db.session import SessionLocal
from src.shopora.modules.setup.service import complete_initial_setup


class BranchCountControl(QWidget):
    """Clean spinbox + explicit up/down buttons without subcontrol overlap."""

    def __init__(self, minimum: int = 1, maximum: int = 500, value: int = 1) -> None:
        super().__init__()
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.spin = QSpinBox()
        self.spin.setRange(minimum, maximum)
        self.spin.setValue(value)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setMinimumHeight(34)
        self.spin.setMinimumWidth(90)

        self.dec_btn = QPushButton("▼")
        self.dec_btn.setObjectName("SpinStepBtn")
        self.dec_btn.setFixedSize(34, 34)
        self.dec_btn.setToolTip("کاهش تعداد شعب")
        self.dec_btn.clicked.connect(self.spin.stepDown)

        self.inc_btn = QPushButton("▲")
        self.inc_btn.setObjectName("SpinStepBtn")
        self.inc_btn.setFixedSize(34, 34)
        self.inc_btn.setToolTip("افزایش تعداد شعب")
        self.inc_btn.clicked.connect(self.spin.stepUp)

        # در چیدمان LeftToRight: سمت چپ دکمه‌ها (▼ و ▲) و سمت راست کادر عدد قرار می‌گیرد
        layout.addWidget(self.dec_btn)
        layout.addWidget(self.inc_btn)
        layout.addWidget(self.spin, stretch=1)

    def value(self) -> int:
        return self.spin.value()

    def setValue(self, val: int) -> None:
        self.spin.setValue(val)


class SetupWizardWindow(QWidget):
    """Two-step RTL initial setup wizard for Shopora."""

    def __init__(self, on_completed=None) -> None:
        super().__init__()
        self.on_completed = on_completed
        self.setWindowTitle("راه‌اندازی اولیه Shopora — نسخه ۱.۰.۰")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(620, 520)

        font = QFont("Tahoma", 10)
        self.setFont(font)
        self._apply_styles()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(14)

        self.step_label = QLabel("مرحله ۱ از ۲: ثبت اطلاعات مدیر اصلی")
        self.step_label.setObjectName("StepHeader")
        main_layout.addWidget(self.step_label)

        self.desc_label = QLabel(
            "لطفاً اطلاعات حساب مدیر اصلی سیستم را وارد کنید تا مدیریت کل و دسترسی‌ها فعال شود."
        )
        self.desc_label.setObjectName("StepDesc")
        self.desc_label.setWordWrap(True)
        main_layout.addWidget(self.desc_label)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_admin_step())
        self.stack.addWidget(self._build_store_step())
        main_layout.addWidget(self.stack, stretch=1)

        nav_layout = QHBoxLayout()
        nav_layout.addStretch()

        self.back_btn = QPushButton("مرحله قبل")
        self.back_btn.setEnabled(False)
        self.back_btn.clicked.connect(self._go_prev)
        nav_layout.addWidget(self.back_btn)

        self.next_btn = QPushButton("مرحله بعد")
        self.next_btn.setObjectName("PrimaryButton")
        self.next_btn.clicked.connect(self._go_next)
        nav_layout.addWidget(self.next_btn)

        main_layout.addLayout(nav_layout)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background-color: #f7f9fc;
                color: #1e293b;
            }
            QLabel#StepHeader {
                font-size: 15px;
                font-weight: bold;
                color: #0f172a;
            }
            QLabel#StepDesc {
                color: #475569;
            }
            QLineEdit, QTextEdit, QSpinBox, QComboBox {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 6px 8px;
            }
            QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {
                border: 1px solid #2563eb;
            }
            QPushButton {
                background-color: #e2e8f0;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 8px 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #cbd5e1;
            }
            QPushButton#SpinStepBtn {
                background-color: #e2e8f0;
                color: #0f172a;
                border: 1px solid #94a3b8;
                border-radius: 6px;
                padding: 0px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#SpinStepBtn:hover {
                background-color: #bfdbfe;
                border-color: #2563eb;
                color: #1e3a8a;
            }
            QPushButton#SpinStepBtn:pressed {
                background-color: #93c5fd;
            }
            QPushButton#PrimaryButton {
                background-color: #2563eb;
                color: #ffffff;
                border: none;
            }
            QPushButton#PrimaryButton:hover {
                background-color: #1d4ed8;
            }
            """
        )

    def _build_admin_step(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setSpacing(10)

        self.first_name_input = QLineEdit()
        self.first_name_input.setPlaceholderText("مثال: کوروش")

        self.last_name_input = QLineEdit()
        self.last_name_input.setPlaceholderText("مثال: رضایی")

        self.mobile_input = QLineEdit()
        self.mobile_input.setPlaceholderText("مثال: 09120000000")

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("نام کاربری ورود به سیستم")

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("حداقل ۶ کاراکتر")

        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_password_input.setPlaceholderText("تکرار رمز عبور")

        form.addRow("نام:", self.first_name_input)
        form.addRow("نام خانوادگی:", self.last_name_input)
        form.addRow("شماره موبایل:", self.mobile_input)
        form.addRow("نام کاربری:", self.username_input)
        form.addRow("رمز عبور:", self.password_input)
        form.addRow("تکرار رمز عبور:", self.confirm_password_input)
        return page

    def _build_store_step(self) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setSpacing(10)

        self.store_name_input = QLineEdit()
        self.store_name_input.setPlaceholderText("مثال: فروشگاه مرکزی شاپورا")

        self.store_address_input = QTextEdit()
        self.store_address_input.setMaximumHeight(68)
        self.store_address_input.setPlaceholderText("نشانی کامل فروشگاه")

        self.branch_count_input = BranchCountControl(minimum=1, maximum=500, value=1)

        self.website_email_input = QLineEdit()
        self.website_email_input.setPlaceholderText("اختیاری — وب‌سایت یا ایمیل فروشگاه")

        self.store_phone_input = QLineEdit()
        self.store_phone_input.setPlaceholderText("مثال: 02188000000")

        self.currency_combo = QComboBox()
        self.currency_combo.addItem("تومان (TOMAN)", "TOMAN")
        self.currency_combo.addItem("ریال (IRR)", "IRR")

        self.extra_info_input = QTextEdit()
        self.extra_info_input.setMaximumHeight(68)
        self.extra_info_input.setPlaceholderText("اختیاری — توضیحات تکمیلی فروشگاه")

        form.addRow("نام فروشگاه:", self.store_name_input)
        form.addRow("آدرس:", self.store_address_input)
        form.addRow("تعداد شعب:", self.branch_count_input)
        form.addRow("ایمیل یا وب‌سایت:", self.website_email_input)
        form.addRow("تلفن ثابت:", self.store_phone_input)
        form.addRow("واحد پول:", self.currency_combo)
        form.addRow("اطلاعات تکمیلی:", self.extra_info_input)
        return page

    def _validate_step_one(self) -> bool:
        if not self.first_name_input.text().strip() or not self.last_name_input.text().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً نام و نام خانوادگی مدیر اصلی را وارد کنید.")
            return False
        if not self.mobile_input.text().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً شماره موبایل مدیر اصلی را وارد کنید.")
            return False
        if not self.username_input.text().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً نام کاربری را وارد کنید.")
            return False
        if len(self.password_input.text()) < 6:
            QMessageBox.warning(self, "خطای اعتبارسنجی", "رمز عبور باید حداقل ۶ کاراکتر باشد.")
            return False
        if self.password_input.text() != self.confirm_password_input.text():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "رمز عبور و تکرار آن یکسان نیستند.")
            return False
        return True

    def _validate_step_two(self) -> bool:
        if not self.store_name_input.text().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً نام فروشگاه را وارد کنید.")
            return False
        if not self.store_address_input.toPlainText().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً آدرس فروشگاه را وارد کنید.")
            return False
        if not self.store_phone_input.text().strip():
            QMessageBox.warning(self, "خطای اعتبارسنجی", "لطفاً تلفن ثابت فروشگاه را وارد کنید.")
            return False
        return True

    def _go_prev(self) -> None:
        if self.stack.currentIndex() > 0:
            self.stack.setCurrentIndex(0)
            self.step_label.setText("مرحله ۱ از ۲: ثبت اطلاعات مدیر اصلی")
            self.desc_label.setText(
                "لطفاً اطلاعات حساب مدیر اصلی سیستم را وارد کنید تا مدیریت کل و دسترسی‌ها فعال شود."
            )
            self.back_btn.setEnabled(False)
            self.next_btn.setText("مرحله بعد")

    def _go_next(self) -> None:
        if self.stack.currentIndex() == 0:
            if not self._validate_step_one():
                return
            self.stack.setCurrentIndex(1)
            self.step_label.setText("مرحله ۲ از ۲: ثبت اطلاعات فروشگاه")
            self.desc_label.setText(
                "اطلاعات پایه فروشگاه را وارد کنید. فیلدهای ایمیل/وب‌سایت و اطلاعات تکمیلی اختیاری هستند."
            )
            self.back_btn.setEnabled(True)
            self.next_btn.setText("تکمیل راه‌اندازی")
        else:
            if not self._validate_step_two():
                return
            self._submit_setup()

    def _submit_setup(self) -> None:
        db = SessionLocal()
        try:
            store, admin_user = complete_initial_setup(
                db,
                admin_first_name=self.first_name_input.text(),
                admin_last_name=self.last_name_input.text(),
                admin_mobile=self.mobile_input.text(),
                admin_username=self.username_input.text(),
                admin_password=self.password_input.text(),
                store_name=self.store_name_input.text(),
                store_address=self.store_address_input.toPlainText(),
                branch_count=self.branch_count_input.value(),
                website_or_email=self.website_email_input.text(),
                store_phone=self.store_phone_input.text(),
                extra_info=self.extra_info_input.toPlainText(),
                currency=self.currency_combo.currentData(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.critical(self, "خطا در ثبت اطلاعات", f"ثبت راه‌اندازی انجام نشد:\n{exc}")
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "راه‌اندازی موفق",
            f"راه‌اندازی فروشگاه «{store.name}» و حساب مدیر اصلی «{admin_user.username}» با موفقیت انجام شد.",
        )
        if callable(self.on_completed):
            self.on_completed(store, admin_user)
        self.close()