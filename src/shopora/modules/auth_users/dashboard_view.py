from PySide6.QtCore import Qt
from src.shopora.modules.accounting.accounting_view import AccountingManagementTab
from src.shopora.modules.pos.pos_view import PosCheckoutTab
from src.shopora.modules.inventory.inventory_view import InventoryManagementTab
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.shopora.db.models import (
    DeletionRequest,
    HiringRequest,
    ReactivationRequest,
    ResignationRequest,
    User,
)
from src.shopora.db.session import SessionLocal
from src.shopora.modules.auth_users.service import (
    activate_user_direct,
    create_user_direct,
    delete_user_account,
    resolve_password_reset,
    review_deletion_request,
    review_hiring_request,
    review_reactivation_request,
    review_resignation_request,
    submit_deletion_request,
    submit_hiring_request,
    submit_reactivation_request,
    submit_resignation_request,
)
from src.shopora.modules.store.store_view import StoreManagementTab


ROLE_LABELS = {
    "main_admin": "مدیر اصلی",
    "department_manager": "مدیر بخش",
    "staff": "کارمند",
}

STATUS_LABELS = {
    "PENDING": "در انتظار بررسی",
    "APPROVED": "تأیید شده",
    "REJECTED": "رد شده",
    "CANCELLED": "لغو شده",
}


class MainDashboardWindow(QWidget):
    """RTL main dashboard with role-aware user management, hiring, deletion, resignation, reactivation, and team roster."""

    def __init__(self, store_name: str, current_user: User) -> None:
        super().__init__()
        self.store_name = store_name
        self.current_user = current_user

        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(980, 660)
        self.setFont(QFont("Tahoma", 10))
        self._apply_styles()

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(12)

        self.header = QLabel()
        self.header.setObjectName("HeaderBar")
        self._refresh_header()
        root.addWidget(self.header)

        if current_user.must_change_password:
            warn = QLabel(
                "توجه: شما با رمز عبور موقت وارد شده‌اید. لطفاً پس از ورود رمز خود را تغییر دهید."
            )
            warn.setObjectName("WarningBanner")
            root.addWidget(warn)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, stretch=1)

        if current_user.role == "main_admin":
            self.tabs.addTab(AccountingManagementTab(current_user=self.current_user), "حسابداری")
            self.tabs.addTab(PosCheckoutTab(current_user=self.current_user), "صندوق فروش (POS)")
            self.tabs.addTab(InventoryManagementTab(current_user=self.current_user), "کالا و انبارداری")
            self.tabs.addTab(self._build_users_tab(), "مدیریت کاربران")
            self.tabs.addTab(self._build_all_staff_overview_tab(), "لیست کارمندان و وضعیت")
            self.tabs.addTab(self._build_hiring_review_tab(), "بررسی درخواست‌های استخدام")
            self.tabs.addTab(self._build_deletion_review_tab(), "بررسی درخواست‌های حذف")
            self.tabs.addTab(self._build_resignation_review_tab(), "بررسی درخواست‌های استعفا")
            self.tabs.addTab(self._build_reactivation_review_tab(), "بررسی درخواست‌های فعال‌سازی")
            self.tabs.addTab(self._build_password_reset_tab(), "بازیابی رمز عبور")
            self.tabs.addTab(
                StoreManagementTab(
                    current_user=self.current_user,
                    on_store_updated=self._on_store_name_updated,
                ),
                "فروشگاه و گزارش فعالیت",
            )
        elif current_user.role == "department_manager":
            self.tabs.addTab(AccountingManagementTab(current_user=self.current_user), "حسابداری")
            self.tabs.addTab(PosCheckoutTab(current_user=self.current_user), "صندوق فروش (POS)")
            self.tabs.addTab(InventoryManagementTab(current_user=self.current_user), "کالا و انبارداری")
            self.tabs.addTab(self._build_my_department_staff_tab(), "کارمندان بخش من")
            self.tabs.addTab(self._build_hiring_submit_tab(), "ثبت درخواست استخدام")
            self.tabs.addTab(self._build_deletion_submit_tab(), "درخواست حذف/اخراج کاربر")
            self.tabs.addTab(self._build_reactivation_submit_tab(), "درخواست فعال‌سازی مجدد")
            self.tabs.addTab(self._build_my_requests_tab(), "وضعیت درخواست‌های من")
        else:
            self.tabs.addTab(AccountingManagementTab(current_user=self.current_user), "حسابداری")
            self.tabs.addTab(PosCheckoutTab(current_user=self.current_user), "صندوق فروش (POS)")
            self.tabs.addTab(InventoryManagementTab(current_user=self.current_user), "موجودی و انبار")
            self.tabs.addTab(self._build_resignation_submit_tab(), "ارسال فرم استعفا")
            self.tabs.addTab(self._build_my_resignations_tab(), "وضعیت استعفای من")

    def _refresh_header(self) -> None:
        self.setWindowTitle(f"Shopora — {self.store_name}")
        self.header.setText(
            f"فروشگاه: {self.store_name}   |   کاربر: {self.current_user.full_name} "
            f"({self.current_user.username})   |   نقش: {ROLE_LABELS.get(self.current_user.role, self.current_user.role)}"
        )

    def _on_store_name_updated(self, new_store_name: str) -> None:
        self.store_name = new_store_name
        self._refresh_header()

    def _refresh_staff_tables(self) -> None:
        if hasattr(self, "users_table"):
            self._load_users_table()
        if hasattr(self, "all_staff_table"):
            self._load_all_staff_table()
        if hasattr(self, "dept_staff_table"):
            self._load_dept_staff_table()

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background-color: #f7f9fc;
                color: #1e293b;
            }
            QLabel#HeaderBar {
                background-color: #e2e8f0;
                color: #0f172a;
                padding: 10px 14px;
                border-radius: 8px;
                font-weight: bold;
            }
            QLabel#WarningBanner {
                background-color: #fef3c7;
                color: #92400e;
                border: 1px solid #f59e0b;
                padding: 8px 12px;
                border-radius: 6px;
            }
            QGroupBox {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                margin-top: 8px;
                padding-top: 12px;
                font-weight: bold;
            }
            QLineEdit, QTextEdit, QComboBox {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 6px 8px;
                font-weight: normal;
            }
            QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
                border: 1px solid #2563eb;
            }
            QPushButton {
                background-color: #e2e8f0;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 7px 14px;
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
            QPushButton#PrimaryButton {
                background-color: #2563eb;
                color: #ffffff;
                border: none;
            }
            QPushButton#PrimaryButton:hover {
                background-color: #1d4ed8;
            }
            QPushButton#SuccessButton {
                background-color: #16a34a;
                color: #ffffff;
                border: none;
            }
            QPushButton#SuccessButton:hover {
                background-color: #15803d;
            }
            QPushButton#DangerButton {
                background-color: #dc2626;
                color: #ffffff;
                border: none;
            }
            QPushButton#DangerButton:hover {
                background-color: #b91c1c;
            }
            QTableWidget {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                gridline-color: #e2e8f0;
            }
            """
        )

    def _build_all_staff_overview_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        self.all_staff_summary = QLabel()
        refresh_btn = QPushButton("به‌روزرسانی لیست کارمندان")
        refresh_btn.clicked.connect(self._load_all_staff_table)
        top_bar.addWidget(self.all_staff_summary)
        top_bar.addStretch()
        top_bar.addWidget(refresh_btn)
        layout.addLayout(top_bar)

        self.all_staff_table = QTableWidget(0, 7)
        self.all_staff_table.setHorizontalHeaderLabels(
            ["نام کاربری", "نام و نام خانوادگی", "نقش", "بخش", "عنوان شغلی", "شماره تماس", "وضعیت"]
        )
        self.all_staff_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.all_staff_table, stretch=1)
        self._load_all_staff_table()
        return tab

    def _load_all_staff_table(self) -> None:
        db = SessionLocal()
        try:
            staff_users = (
                db.query(User)
                .filter(User.role.in_(["staff", "department_manager"]))
                .order_by(User.department.asc(), User.id.asc())
                .all()
            )
            active_count = sum(1 for u in staff_users if u.is_active)
            inactive_count = len(staff_users) - active_count
            self.all_staff_summary.setText(
                f"کل پرسنل (کارمند و مدیر بخش): {len(staff_users)}   |   فعال: {active_count}   |   غیرفعال: {inactive_count}"
            )
            self.all_staff_table.setRowCount(len(staff_users))
            for row_idx, u in enumerate(staff_users):
                vals = [
                    u.username,
                    u.full_name,
                    ROLE_LABELS.get(u.role, u.role),
                    u.department or "—",
                    u.job_title or "—",
                    u.phone or "—",
                    "فعال" if u.is_active else "غیرفعال",
                ]
                for col_idx, val in enumerate(vals):
                    self.all_staff_table.setItem(row_idx, col_idx, QTableWidgetItem(val))
        finally:
            db.close()

    def _build_my_department_staff_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        self.dept_staff_summary = QLabel()
        refresh_btn = QPushButton("به‌روزرسانی کارمندان بخش")
        refresh_btn.clicked.connect(self._load_dept_staff_table)
        top_bar.addWidget(self.dept_staff_summary)
        top_bar.addStretch()
        top_bar.addWidget(refresh_btn)
        layout.addLayout(top_bar)

        self.dept_staff_table = QTableWidget(0, 6)
        self.dept_staff_table.setHorizontalHeaderLabels(
            ["نام کاربری", "نام و نام خانوادگی", "بخش", "عنوان شغلی", "شماره تماس", "وضعیت"]
        )
        self.dept_staff_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.dept_staff_table, stretch=1)
        self._load_dept_staff_table()
        return tab

    def _load_dept_staff_table(self) -> None:
        db = SessionLocal()
        try:
            dept_name = (self.current_user.department or "").strip()
            approved_names = {
                r.applicant_name.strip()
                for r in db.query(HiringRequest)
                .filter(
                    HiringRequest.requester_id == self.current_user.id,
                    HiringRequest.status == "APPROVED",
                )
                .all()
            }

            candidates = db.query(User).filter(User.role == "staff").order_by(User.id.asc()).all()
            members: list[User] = []
            for u in candidates:
                same_dept = bool(dept_name) and (u.department or "").strip() == dept_name
                hired_by_me = u.full_name.strip() in approved_names
                if same_dept or hired_by_me:
                    members.append(u)

            active_count = sum(1 for u in members if u.is_active)
            inactive_count = len(members) - active_count
            label_dept = dept_name if dept_name else "تعیین‌نشده"
            self.dept_staff_summary.setText(
                f"بخش: {label_dept}   |   تعداد کارمندان: {len(members)}   |   فعال: {active_count}   |   غیرفعال: {inactive_count}"
            )
            self.dept_staff_table.setRowCount(len(members))
            for row_idx, u in enumerate(members):
                vals = [
                    u.username,
                    u.full_name,
                    u.department or "—",
                    u.job_title or "—",
                    u.phone or "—",
                    "فعال" if u.is_active else "غیرفعال",
                ]
                for col_idx, val in enumerate(vals):
                    self.dept_staff_table.setItem(row_idx, col_idx, QTableWidgetItem(val))
        finally:
            db.close()

    def _build_users_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)

        box = QGroupBox("ایجاد کاربر یا مدیر بخش جدید")
        form = QFormLayout(box)

        self.new_u_username = QLineEdit()
        self.new_u_fullname = QLineEdit()
        self.new_u_phone = QLineEdit()
        self.new_u_role = QComboBox()
        self.new_u_role.addItem("مدیر بخش", "department_manager")
        self.new_u_role.addItem("کارمند", "staff")
        self.new_u_dept = QLineEdit()
        self.new_u_job = QLineEdit()
        self.new_u_pass = QLineEdit()
        self.new_u_pass.setEchoMode(QLineEdit.EchoMode.Password)

        form.addRow("نام کاربری:", self.new_u_username)
        form.addRow("نام و نام خانوادگی:", self.new_u_fullname)
        form.addRow("شماره تماس:", self.new_u_phone)
        form.addRow("نقش:", self.new_u_role)
        form.addRow("بخش:", self.new_u_dept)
        form.addRow("عنوان شغلی:", self.new_u_job)
        form.addRow("رمز عبور اولیه:", self.new_u_pass)

        create_btn = QPushButton("ثبت کاربر")
        create_btn.setObjectName("PrimaryButton")
        create_btn.clicked.connect(self._create_user)
        form.addRow("", create_btn)
        layout.addWidget(box)

        action_bar = QHBoxLayout()
        activate_btn = QPushButton("فعال‌سازی مستقیم کاربر انتخاب‌شده")
        activate_btn.setObjectName("SuccessButton")
        activate_btn.clicked.connect(self._activate_selected_user)

        delete_btn = QPushButton("حذف مستقیم کاربر انتخاب‌شده (فقط مدیر اصلی)")
        delete_btn.setObjectName("DangerButton")
        delete_btn.clicked.connect(self._delete_selected_user)

        refresh_btn = QPushButton("به‌روزرسانی لیست کاربران")
        refresh_btn.clicked.connect(self._load_users_table)

        action_bar.addWidget(activate_btn)
        action_bar.addWidget(delete_btn)
        action_bar.addStretch()
        action_bar.addWidget(refresh_btn)
        layout.addLayout(action_bar)

        self.users_table = QTableWidget(0, 6)
        self.users_table.setHorizontalHeaderLabels(
            ["شناسه", "نام کاربری", "نام کامل", "نقش", "بخش", "وضعیت"]
        )
        self.users_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.users_table, stretch=1)
        self._load_users_table()
        return tab

    def _activate_selected_user(self) -> None:
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "انتخاب کاربر", "لطفاً یک کاربر را از جدول انتخاب کنید.")
            return

        id_item = self.users_table.item(row, 0)
        if not id_item:
            return

        target_id = int(id_item.text())
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            activated = activate_user_direct(db, actor=actor, target_user_id=target_id)
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در فعال‌سازی", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "فعال‌سازی موفق",
            f"حساب کاربری «{activated.username}» ({activated.full_name}) دوباره فعال شد.",
        )
        self._refresh_staff_tables()

    def _create_user(self) -> None:
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            user = create_user_direct(
                db,
                actor=actor,
                username=self.new_u_username.text(),
                full_name=self.new_u_fullname.text(),
                phone=self.new_u_phone.text(),
                role=self.new_u_role.currentData(),
                department=self.new_u_dept.text(),
                job_title=self.new_u_job.text(),
                password=self.new_u_pass.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ایجاد کاربر", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "ثبت موفق", f"کاربر «{user.username}» ایجاد شد.")
        self.new_u_username.clear()
        self.new_u_fullname.clear()
        self.new_u_phone.clear()
        self.new_u_dept.clear()
        self.new_u_job.clear()
        self.new_u_pass.clear()
        self._refresh_staff_tables()

    def _delete_selected_user(self) -> None:
        row = self.users_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "انتخاب کاربر", "لطفاً یک کاربر را از جدول انتخاب کنید.")
            return

        id_item = self.users_table.item(row, 0)
        username_item = self.users_table.item(row, 1)
        role_item = self.users_table.item(row, 3)

        if not id_item:
            return

        target_id = int(id_item.text())
        target_username = username_item.text() if username_item else str(target_id)
        target_role_text = role_item.text() if role_item else ""

        if target_role_text == ROLE_LABELS["main_admin"]:
            QMessageBox.warning(self, "غیرقابل حذف", "حساب مدیر اصلی قابل حذف نیست.")
            return

        confirm = QMessageBox.question(
            self,
            "تأیید حذف کاربر",
            f"آیا از حذف کامل حساب کاربری «{target_username}» اطمینان دارید؟",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            deleted_name = delete_user_account(
                db,
                actor=actor,
                target_user_id=target_id,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در حذف کاربر", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "حذف موفق", f"کاربر «{deleted_name}» حذف شد.")
        self._refresh_staff_tables()
        if hasattr(self, "deletion_review_table"):
            self._load_deletion_review_table()

    def _load_users_table(self) -> None:
        db = SessionLocal()
        try:
            users = db.query(User).order_by(User.id.asc()).all()
            self.users_table.setRowCount(len(users))
            for row_idx, u in enumerate(users):
                vals = [
                    str(u.id),
                    u.username,
                    u.full_name,
                    ROLE_LABELS.get(u.role, u.role),
                    u.department or "—",
                    "فعال" if u.is_active else "غیرفعال",
                ]
                for col_idx, val in enumerate(vals):
                    self.users_table.setItem(row_idx, col_idx, QTableWidgetItem(val))
        finally:
            db.close()

    def _build_hiring_submit_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        box = QGroupBox("فرم ثبت درخواست استخدام")
        form = QFormLayout(box)

        self.h_first_name = QLineEdit()
        self.h_last_name = QLineEdit()
        self.h_phone = QLineEdit()
        self.h_address = QTextEdit()
        self.h_address.setMaximumHeight(60)
        self.h_history = QTextEdit()
        self.h_history.setMaximumHeight(60)
        self.h_details = QTextEdit()
        self.h_details.setMaximumHeight(60)
        self.h_dept = QLineEdit(self.current_user.department or "")
        self.h_job = QLineEdit()

        form.addRow("نام متقاضی:", self.h_first_name)
        form.addRow("نام خانوادگی متقاضی:", self.h_last_name)
        form.addRow("شماره تماس:", self.h_phone)
        form.addRow("نشانی منزل:", self.h_address)
        form.addRow("سوابق کاری (اختیاری):", self.h_history)
        form.addRow("توضیحات استخدام (اختیاری):", self.h_details)
        form.addRow("بخش:", self.h_dept)
        form.addRow("عنوان شغلی:", self.h_job)

        btn = QPushButton("ارسال درخواست استخدام")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._submit_hiring)
        form.addRow("", btn)
        layout.addWidget(box)
        layout.addStretch()
        return tab

    def _submit_hiring(self) -> None:
        db = SessionLocal()
        try:
            requester = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_hiring_request(
                db,
                requester=requester,
                first_name=self.h_first_name.text(),
                last_name=self.h_last_name.text(),
                phone=self.h_phone.text(),
                home_address=self.h_address.toPlainText(),
                work_history=self.h_history.toPlainText(),
                hiring_details=self.h_details.toPlainText(),
                department=self.h_dept.text(),
                job_title=self.h_job.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ارسال درخواست", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "ارسال موفق",
            f"درخواست استخدام شماره #{req.id} برای «{req.applicant_name}» ثبت شد.",
        )
        self.h_first_name.clear()
        self.h_last_name.clear()
        self.h_phone.clear()
        self.h_address.clear()
        self.h_history.clear()
        self.h_details.clear()
        self.h_job.clear()
        if hasattr(self, "hiring_review_table"):
            self._load_hiring_review_table()
        if hasattr(self, "my_hiring_table"):
            self._load_my_hiring_table()

    def _build_hiring_review_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        btn_bar = QHBoxLayout()
        approve_btn = QPushButton("تأیید و ساخت حساب کاربری")
        approve_btn.setObjectName("PrimaryButton")
        approve_btn.clicked.connect(self._approve_selected_hiring)

        reject_btn = QPushButton("رد درخواست (با دلیل اجباری)")
        reject_btn.setObjectName("DangerButton")
        reject_btn.clicked.connect(self._reject_selected_hiring)

        refresh_btn = QPushButton("به‌روزرسانی")
        refresh_btn.clicked.connect(self._load_hiring_review_table)

        btn_bar.addWidget(approve_btn)
        btn_bar.addWidget(reject_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(refresh_btn)
        layout.addLayout(btn_bar)

        self.hiring_review_table = QTableWidget(0, 7)
        self.hiring_review_table.setHorizontalHeaderLabels(
            ["شناسه", "نام و نام خانوادگی متقاضی", "بخش", "عنوان شغلی", "تلفن", "وضعیت", "دلیل رد"]
        )
        self.hiring_review_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.hiring_review_table, stretch=1)
        self._load_hiring_review_table()
        return tab

    def _selected_row_id(self, table: QTableWidget) -> int | None:
        row = table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "انتخاب ردیف", "لطفاً یک ردیف را از جدول انتخاب کنید.")
            return None
        item = table.item(row, 0)
        return int(item.text()) if item else None

    def _approve_selected_hiring(self) -> None:
        req_id = self._selected_row_id(self.hiring_review_table)
        if req_id is None:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            req, created_user = review_hiring_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=True,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در تأیید", str(exc))
            return
        finally:
            db.close()

        msg = f"درخواست #{req.id} تأیید شد."
        if created_user:
            msg += (
                f"\nحساب کاربری ساخته شد:\n"
                f"نام و نام خانوادگی: {created_user.full_name}\n"
                f"نام کاربری: {created_user.username}\n"
                f"(نیازمند تغییر رمز در اولین ورود)"
            )
        QMessageBox.information(self, "تأیید درخواست", msg)
        self._load_hiring_review_table()
        self._refresh_staff_tables()

    def _reject_selected_hiring(self) -> None:
        req_id = self._selected_row_id(self.hiring_review_table)
        if req_id is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            "دلیل رد درخواست استخدام",
            "لطفاً دلیل رد درخواست را وارد کنید (اجباری):",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            review_hiring_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=False,
                rejection_reason=reason,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در رد درخواست", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "رد درخواست", "درخواست استخدام با ثبت دلیل رد شد.")
        self._load_hiring_review_table()

    def _load_hiring_review_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = db.query(HiringRequest).order_by(HiringRequest.id.desc()).all()
            self.hiring_review_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.applicant_name,
                    r.department,
                    r.job_title,
                    r.phone,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.hiring_review_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_deletion_submit_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        box = QGroupBox("فرم درخواست حذف / اخراج کاربر (ارسال به مدیر اصلی)")
        form = QFormLayout(box)

        self.d_target_username = QLineEdit()
        self.d_target_username.setPlaceholderText("نام کاربری فرد مورد نظر")
        self.d_reason = QTextEdit()
        self.d_reason.setMaximumHeight(70)
        self.d_reason.setPlaceholderText("دلیل درخواست حذف / اخراج (اجباری)")

        btn = QPushButton("ارسال درخواست حذف به مدیر اصلی")
        btn.setObjectName("DangerButton")
        btn.clicked.connect(self._submit_deletion)

        form.addRow("نام کاربری هدف:", self.d_target_username)
        form.addRow("دلیل درخواست:", self.d_reason)
        form.addRow("", btn)
        layout.addWidget(box)
        layout.addStretch()
        return tab

    def _submit_deletion(self) -> None:
        db = SessionLocal()
        try:
            requester = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_deletion_request(
                db,
                requester=requester,
                target_username=self.d_target_username.text(),
                reason=self.d_reason.toPlainText(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت درخواست حذف", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "ثبت موفق",
            f"درخواست حذف شماره #{req.id} برای «{req.target_username_snapshot}» ارسال شد.",
        )
        self.d_target_username.clear()
        self.d_reason.clear()
        if hasattr(self, "my_deletion_table"):
            self._load_my_deletion_table()

    def _build_deletion_review_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        btn_bar = QHBoxLayout()
        approve_btn = QPushButton("تأیید و حذف کامل کاربر")
        approve_btn.setObjectName("DangerButton")
        approve_btn.clicked.connect(self._approve_selected_deletion)

        reject_btn = QPushButton("رد درخواست حذف (کاربر حذف نمی‌شود)")
        reject_btn.clicked.connect(self._reject_selected_deletion)

        refresh_btn = QPushButton("به‌روزرسانی")
        refresh_btn.clicked.connect(self._load_deletion_review_table)

        btn_bar.addWidget(approve_btn)
        btn_bar.addWidget(reject_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(refresh_btn)
        layout.addLayout(btn_bar)

        self.deletion_review_table = QTableWidget(0, 6)
        self.deletion_review_table.setHorizontalHeaderLabels(
            ["شناسه", "نام کاربری هدف", "نام کامل هدف", "دلیل درخواست", "وضعیت", "دلیل رد"]
        )
        self.deletion_review_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.deletion_review_table, stretch=1)
        self._load_deletion_review_table()
        return tab

    def _approve_selected_deletion(self) -> None:
        req_id = self._selected_row_id(self.deletion_review_table)
        if req_id is None:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            req = review_deletion_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=True,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در تأیید حذف", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "حذف انجام شد",
            f"درخواست حذف #{req.id} تأیید شد و کاربر «{req.target_username_snapshot}» حذف گردید.",
        )
        self._load_deletion_review_table()
        self._refresh_staff_tables()

    def _reject_selected_deletion(self) -> None:
        req_id = self._selected_row_id(self.deletion_review_table)
        if req_id is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            "دلیل رد درخواست حذف",
            "لطفاً دلیل رد درخواست حذف را وارد کنید (اجباری):",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            review_deletion_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=False,
                rejection_reason=reason,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در رد درخواست", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "درخواست رد شد",
            "درخواست حذف رد شد و کاربر مورد نظر حذف نگردید.",
        )
        self._load_deletion_review_table()

    def _load_deletion_review_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = db.query(DeletionRequest).order_by(DeletionRequest.id.desc()).all()
            self.deletion_review_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.target_username_snapshot,
                    r.target_fullname_snapshot,
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.deletion_review_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_reactivation_submit_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        box = QGroupBox("فرم درخواست فعال‌سازی مجدد کاربر غیرفعال (ارسال به مدیر اصلی)")
        form = QFormLayout(box)

        self.ra_target_username = QLineEdit()
        self.ra_target_username.setPlaceholderText("نام کاربری فرد غیرفعال‌شده")
        self.ra_reason = QTextEdit()
        self.ra_reason.setMaximumHeight(70)
        self.ra_reason.setPlaceholderText("دلیل درخواست فعال‌سازی مجدد (اجباری)")

        btn = QPushButton("ارسال درخواست فعال‌سازی به مدیر اصلی")
        btn.setObjectName("SuccessButton")
        btn.clicked.connect(self._submit_reactivation)

        form.addRow("نام کاربری هدف:", self.ra_target_username)
        form.addRow("دلیل درخواست:", self.ra_reason)
        form.addRow("", btn)
        layout.addWidget(box)
        layout.addStretch()
        return tab

    def _submit_reactivation(self) -> None:
        db = SessionLocal()
        try:
            requester = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_reactivation_request(
                db,
                requester=requester,
                target_username=self.ra_target_username.text(),
                reason=self.ra_reason.toPlainText(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ثبت درخواست فعال‌سازی", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "ثبت موفق",
            f"درخواست فعال‌سازی شماره #{req.id} برای «{req.target_username_snapshot}» ارسال شد.",
        )
        self.ra_target_username.clear()
        self.ra_reason.clear()
        if hasattr(self, "my_reactivation_table"):
            self._load_my_reactivation_table()

    def _build_reactivation_review_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        btn_bar = QHBoxLayout()
        approve_btn = QPushButton("تأیید و فعال‌سازی حساب کاربر")
        approve_btn.setObjectName("SuccessButton")
        approve_btn.clicked.connect(self._approve_selected_reactivation)

        reject_btn = QPushButton("رد درخواست فعال‌سازی (با دلیل اجباری)")
        reject_btn.setObjectName("DangerButton")
        reject_btn.clicked.connect(self._reject_selected_reactivation)

        refresh_btn = QPushButton("به‌روزرسانی")
        refresh_btn.clicked.connect(self._load_reactivation_review_table)

        btn_bar.addWidget(approve_btn)
        btn_bar.addWidget(reject_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(refresh_btn)
        layout.addLayout(btn_bar)

        self.reactivation_review_table = QTableWidget(0, 6)
        self.reactivation_review_table.setHorizontalHeaderLabels(
            ["شناسه", "نام کاربری هدف", "نام کامل هدف", "دلیل درخواست", "وضعیت", "دلیل رد"]
        )
        self.reactivation_review_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.reactivation_review_table, stretch=1)
        self._load_reactivation_review_table()
        return tab

    def _approve_selected_reactivation(self) -> None:
        req_id = self._selected_row_id(self.reactivation_review_table)
        if req_id is None:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            req = review_reactivation_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=True,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در تأیید فعال‌سازی", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "فعال‌سازی انجام شد",
            f"درخواست فعال‌سازی #{req.id} تأیید شد و حساب «{req.target_username_snapshot}» فعال گردید.",
        )
        self._load_reactivation_review_table()
        self._refresh_staff_tables()

    def _reject_selected_reactivation(self) -> None:
        req_id = self._selected_row_id(self.reactivation_review_table)
        if req_id is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            "دلیل رد درخواست فعال‌سازی",
            "لطفاً دلیل رد درخواست فعال‌سازی را وارد کنید (اجباری):",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            review_reactivation_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=False,
                rejection_reason=reason,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در رد درخواست", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "درخواست رد شد",
            "درخواست فعال‌سازی رد شد و حساب کاربر غیرفعال باقی ماند.",
        )
        self._load_reactivation_review_table()

    def _load_reactivation_review_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = db.query(ReactivationRequest).order_by(ReactivationRequest.id.desc()).all()
            self.reactivation_review_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.target_username_snapshot,
                    r.target_fullname_snapshot,
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.reactivation_review_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_resignation_submit_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        box = QGroupBox("فرم ارسال درخواست استعفا به مدیر اصلی")
        form = QFormLayout(box)

        self.r_reason = QTextEdit()
        self.r_reason.setMaximumHeight(80)
        self.r_reason.setPlaceholderText("دلیل استعفا را وارد کنید (اجباری)")

        btn = QPushButton("ارسال درخواست استعفا")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._submit_resignation)

        form.addRow("دلیل استعفا:", self.r_reason)
        form.addRow("", btn)
        layout.addWidget(box)
        layout.addStretch()
        return tab

    def _submit_resignation(self) -> None:
        db = SessionLocal()
        try:
            requester = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_resignation_request(
                db,
                requester=requester,
                reason=self.r_reason.toPlainText(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در ارسال استعفا", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(
            self,
            "ارسال موفق",
            f"درخواست استعفا شماره #{req.id} به مدیر اصلی ارسال شد.",
        )
        self.r_reason.clear()
        if hasattr(self, "my_resignations_table"):
            self._load_my_resignations_table()

    def _build_my_resignations_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        refresh_btn = QPushButton("به‌روزرسانی وضعیت")
        refresh_btn.clicked.connect(self._load_my_resignations_table)
        layout.addWidget(refresh_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        self.my_resignations_table = QTableWidget(0, 4)
        self.my_resignations_table.setHorizontalHeaderLabels(
            ["شناسه", "دلیل استعفا", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_resignations_table, stretch=1)
        self._load_my_resignations_table()
        return tab

    def _load_my_resignations_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = (
                db.query(ResignationRequest)
                .filter(ResignationRequest.requester_id == self.current_user.id)
                .order_by(ResignationRequest.id.desc())
                .all()
            )
            self.my_resignations_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.my_resignations_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_resignation_review_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        btn_bar = QHBoxLayout()
        approve_btn = QPushButton("تأیید استعفا و غیرفعال‌سازی حساب")
        approve_btn.setObjectName("PrimaryButton")
        approve_btn.clicked.connect(self._approve_selected_resignation)

        reject_btn = QPushButton("رد استعفا (با دلیل اجباری)")
        reject_btn.setObjectName("DangerButton")
        reject_btn.clicked.connect(self._reject_selected_resignation)

        refresh_btn = QPushButton("به‌روزرسانی")
        refresh_btn.clicked.connect(self._load_resignation_review_table)

        btn_bar.addWidget(approve_btn)
        btn_bar.addWidget(reject_btn)
        btn_bar.addStretch()
        btn_bar.addWidget(refresh_btn)
        layout.addLayout(btn_bar)

        self.resignation_review_table = QTableWidget(0, 6)
        self.resignation_review_table.setHorizontalHeaderLabels(
            ["شناسه", "شناسه کاربر", "دلیل استعفا", "وضعیت", "دلیل رد", "تاریخ"]
        )
        self.resignation_review_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.resignation_review_table, stretch=1)
        self._load_resignation_review_table()
        return tab

    def _approve_selected_resignation(self) -> None:
        req_id = self._selected_row_id(self.resignation_review_table)
        if req_id is None:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            req = review_resignation_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=True,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در تأیید استعفا", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "تأیید استعفا", f"درخواست استعفا #{req.id} تأیید شد.")
        self._load_resignation_review_table()
        self._refresh_staff_tables()

    def _reject_selected_resignation(self) -> None:
        req_id = self._selected_row_id(self.resignation_review_table)
        if req_id is None:
            return
        reason, ok = QInputDialog.getText(
            self,
            "دلیل رد درخواست استعفا",
            "لطفاً دلیل رد درخواست استعفا را وارد کنید (اجباری):",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            reviewer = db.query(User).filter(User.id == self.current_user.id).first()
            review_resignation_request(
                db,
                reviewer=reviewer,
                request_id=req_id,
                approve=False,
                rejection_reason=reason,
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در رد استعفا", str(exc))
            return
        finally:
            db.close()

        QMessageBox.information(self, "رد استعفا", "درخواست استعفا با ثبت دلیل رد شد.")
        self._load_resignation_review_table()

    def _load_resignation_review_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = db.query(ResignationRequest).order_by(ResignationRequest.id.desc()).all()
            self.resignation_review_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    str(r.requester_id),
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                    r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.resignation_review_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_my_requests_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        refresh_btn = QPushButton("به‌روزرسانی وضعیت‌ها")
        refresh_btn.clicked.connect(self._load_my_requests_tables)
        layout.addWidget(refresh_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(QLabel("درخواست‌های استخدام ثبت‌شده توسط من:"))
        self.my_hiring_table = QTableWidget(0, 5)
        self.my_hiring_table.setHorizontalHeaderLabels(
            ["شناسه", "متقاضی", "عنوان شغلی", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_hiring_table, stretch=1)

        layout.addWidget(QLabel("درخواست‌های حذف / اخراج ثبت‌شده توسط من:"))
        self.my_deletion_table = QTableWidget(0, 5)
        self.my_deletion_table.setHorizontalHeaderLabels(
            ["شناسه", "کاربر هدف", "دلیل درخواست", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_deletion_table, stretch=1)

        layout.addWidget(QLabel("درخواست‌های فعال‌سازی مجدد ثبت‌شده توسط من:"))
        self.my_reactivation_table = QTableWidget(0, 5)
        self.my_reactivation_table.setHorizontalHeaderLabels(
            ["شناسه", "کاربر هدف", "دلیل درخواست", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_reactivation_table, stretch=1)

        self._load_my_requests_tables()
        return tab

    def _load_my_requests_tables(self) -> None:
        self._load_my_hiring_table()
        self._load_my_deletion_table()
        self._load_my_reactivation_table()

    def _load_my_hiring_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = (
                db.query(HiringRequest)
                .filter(HiringRequest.requester_id == self.current_user.id)
                .order_by(HiringRequest.id.desc())
                .all()
            )
            self.my_hiring_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.applicant_name,
                    r.job_title,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.my_hiring_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _load_my_deletion_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = (
                db.query(DeletionRequest)
                .filter(DeletionRequest.requester_id == self.current_user.id)
                .order_by(DeletionRequest.id.desc())
                .all()
            )
            self.my_deletion_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.target_username_snapshot,
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.my_deletion_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _load_my_reactivation_table(self) -> None:
        db = SessionLocal()
        try:
            reqs = (
                db.query(ReactivationRequest)
                .filter(ReactivationRequest.requester_id == self.current_user.id)
                .order_by(ReactivationRequest.id.desc())
                .all()
            )
            self.my_reactivation_table.setRowCount(len(reqs))
            for r_idx, r in enumerate(reqs):
                vals = [
                    str(r.id),
                    r.target_username_snapshot,
                    r.reason,
                    STATUS_LABELS.get(r.status, r.status),
                    r.rejection_reason or "—",
                ]
                for c_idx, v in enumerate(vals):
                    self.my_reactivation_table.setItem(r_idx, c_idx, QTableWidgetItem(v))
        finally:
            db.close()

    def _build_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        box = QGroupBox("بازیابی رمز عبور کاربر")
        form = QFormLayout(box)

        self.pr_username = QLineEdit()
        self.pr_reason = QLineEdit()
        self.pr_mode = QComboBox()
        self.pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.pr_mode.addItem("تعیین رمز عبور جدید", "SET_NEW_PASSWORD")
        self.pr_new_pass = QLineEdit()
        self.pr_new_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.pr_new_pass.setPlaceholderText("فقط در حالت تعیین رمز جدید (حداقل ۶ کاراکتر)")

        form.addRow("نام کاربری مقصد:", self.pr_username)
        form.addRow("دلیل درخواست (اجباری):", self.pr_reason)
        form.addRow("نوع اقدام:", self.pr_mode)
        form.addRow("رمز عبور جدید:", self.pr_new_pass)

        btn = QPushButton("انجام بازیابی رمز")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._do_password_reset)
        form.addRow("", btn)
        layout.addWidget(box)
        layout.addStretch()
        return tab

    def _do_password_reset(self) -> None:
        db = SessionLocal()
        try:
            actor = db.query(User).filter(User.id == self.current_user.id).first()
            _, temp_pass = resolve_password_reset(
                db,
                actor=actor,
                target_username=self.pr_username.text(),
                reason=self.pr_reason.text(),
                mode=self.pr_mode.currentData(),
                new_password=self.pr_new_pass.text(),
            )
        except Exception as exc:
            db.rollback()
            QMessageBox.warning(self, "خطا در بازیابی رمز", str(exc))
            return
        finally:
            db.close()

        if temp_pass:
            QMessageBox.information(
                self,
                "رمز موقت صادر شد",
                f"رمز موقت یک‌بارمصرف برای کاربر «{self.pr_username.text().strip()}»:\n\n{temp_pass}",
            )
        else:
            QMessageBox.information(self, "انجام شد", "رمز عبور جدید با موفقیت ثبت شد.")
        self.pr_username.clear()
        self.pr_reason.clear()
        self.pr_new_pass.clear()