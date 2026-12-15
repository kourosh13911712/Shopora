from PySide6.QtCore import QObject, QEvent, QPoint, Qt
from PySide6.QtGui import QFont, QColor, QPainter, QPolygon
from PySide6.QtWidgets import (
    QStyle,
    QStyleOptionSpinBox,
    QProxyStyle,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QAbstractSpinBox,
    QSpinBox,
)

from src.shopora.db.models import (
    PasswordResetRequest,
    DeletionRequest,
    HiringRequest,
    ReactivationRequest,
    ResignationRequest,
    User,
)
from src.shopora.db.session import SessionLocal, ensure_password_reset_columns
from src.shopora.modules.accounting.accounting_view import AccountingManagementTab
from src.shopora.modules.auth_users.service import (
    activate_user_direct,
    create_user_direct,
    delete_user_account,
    resolve_password_reset,
    change_user_password,
    submit_password_reset_request,
    review_password_reset_request,
    forward_password_reset_request,
    review_deletion_request,
    review_hiring_request,
    review_reactivation_request,
    review_resignation_request,
    submit_deletion_request,
    submit_hiring_request,
    submit_reactivation_request,
    submit_resignation_request,
)
from src.shopora.modules.inventory.inventory_view import InventoryManagementTab
from src.shopora.modules.pos.pos_view import PosCheckoutTab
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






class _SpinBoxArrowPainter(QObject):
    def __init__(self, dark_mode: bool = False, parent=None):
        super().__init__(parent)
        self.dark_mode = dark_mode

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint and isinstance(obj, QSpinBox):
            obj.paintEvent(event)

            h = obj.height()
            btn_w = 22
            left_x = 1

            up_y = 1
            up_h = max(6, (h - 2) // 2)
            down_y = up_y + up_h
            down_h = max(6, (h - 2) - up_h)

            painter = QPainter()
            if not painter.begin(obj):
                return True

            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            arrow_color = QColor("#f8fafc") if self.dark_mode else QColor("#0f172a")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(arrow_color)

            # مثلث بالا در نیمه بالایی ستون سمت چپ
            ucx = left_x + btn_w // 2
            ucy = up_y + up_h // 2
            painter.drawPolygon(QPolygon([
                QPoint(ucx, ucy - 3),
                QPoint(ucx - 4, ucy + 2),
                QPoint(ucx + 4, ucy + 2),
            ]))

            # مثلث پایین در نیمه پایینی ستون سمت چپ
            dcx = left_x + btn_w // 2
            dcy = down_y + down_h // 2
            painter.drawPolygon(QPolygon([
                QPoint(dcx, dcy + 3),
                QPoint(dcx - 4, dcy - 2),
                QPoint(dcx + 4, dcy - 2),
            ]))

            painter.end()
            return True

        return super().eventFilter(obj, event)

class MainDashboardWindow(QWidget):
    """RTL v1.0.1 dashboard with QSplitter dual-pane layout, grouped right navigation, and Light/Dark theme."""

    def __init__(self, store_name: str, current_user: User) -> None:
        super().__init__()
        self.store_name = store_name
        ensure_password_reset_columns()
        self.current_user = current_user
        if getattr(self.current_user, "must_change_password", False):
            QTimer.singleShot(200, self._open_change_password_dialog)
        self.dark_mode = False
        self._page_by_key: dict[str, QWidget] = {}
        self._tree_item_by_key: dict[str, QTreeWidgetItem] = {}

        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(1024, 680)
        self.setFont(QFont("Tahoma", 10))

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        self.header = QLabel()
        self.header.setObjectName("HeaderBar")
        self._refresh_header()
        top_bar.addWidget(self.header, stretch=1)

        self.theme_btn = QPushButton("🌙 تم تاریک")
        self.theme_btn.setObjectName("ThemeToggleBtn")
        self.theme_btn.clicked.connect(self._toggle_theme)
        top_bar.addWidget(self.theme_btn)

        root.addLayout(top_bar)

        if current_user.must_change_password:
            warn = QLabel(
                "توجه: شما با رمز عبور موقت وارد شده‌اید. لطفاً پس از ورود رمز خود را تغییر دهید."
            )
            warn.setObjectName("WarningBanner")
            root.addWidget(warn)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        root.addWidget(self.splitter, stretch=1)

        # بخش سمت چپ در مختصات افقی یا اول در چیدمان RTL:
        # در چیدمان RightToLeft، اولین ویجت اضافه شده به QSplitter در سمت راست قرار می‌گیرد
        # و دومین ویجت در سمت چپ قرار می‌گیرد.
        self.nav_panel = self._build_right_nav_panel()
        self.content_stack = QStackedWidget()
        self.content_stack.setObjectName("ContentStack")

        self.splitter.addWidget(self.nav_panel)
        self.splitter.addWidget(self.content_stack)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([270, 750])

        self._populate_navigation_and_pages()
        self._apply_styles()

    def _build_right_nav_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("RightNavPanel")
        panel.setMinimumWidth(200)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        title = QLabel("منوی بخش‌ها")
        title.setObjectName("NavTitle")
        layout.addWidget(title)

        self.nav_tree = QTreeWidget()
        self.nav_tree.setObjectName("NavTree")
        self.nav_tree.setHeaderHidden(True)
        self.nav_tree.setIndentation(16)
        self.nav_tree.itemClicked.connect(self._on_tree_item_clicked)
        self.nav_tree.currentItemChanged.connect(self._on_tree_current_changed)
        layout.addWidget(self.nav_tree, stretch=1)

        return panel

    def _add_group_node(self, group_title: str) -> QTreeWidgetItem:
        group_item = QTreeWidgetItem([group_title])
        group_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        font = group_item.font(0)
        font.setBold(True)
        group_item.setFont(0, font)
        self.nav_tree.addTopLevelItem(group_item)
        group_item.setExpanded(True)
        return group_item

    def _register_leaf_page(
        self,
        *,
        key: str,
        title: str,
        widget: QWidget,
        parent_group: QTreeWidgetItem | None = None,
    ) -> None:
        self._page_by_key[key] = widget
        self.content_stack.addWidget(widget)

        item = QTreeWidgetItem([title])
        item.setData(0, Qt.ItemDataRole.UserRole, key)
        if parent_group is not None:
            parent_group.addChild(item)
        else:
            self.nav_tree.addTopLevelItem(item)
        self._tree_item_by_key[key] = item

    def _populate_navigation_and_pages(self) -> None:
        role = self.current_user.role
        first_key: str | None = None

        ops_group = self._add_group_node("عملیات فروشگاه")
        self._register_leaf_page(
            key="accounting",
            title="حسابداری",
            widget=AccountingManagementTab(current_user=self.current_user),
            parent_group=ops_group,
        )
        self._register_leaf_page(
            key="pos",
            title="صندوق فروش (POS)",
            widget=PosCheckoutTab(current_user=self.current_user),
            parent_group=ops_group,
        )
        inventory_title = "کالا و انبارداری" if role in {"main_admin", "department_manager"} else "موجودی و انبار"
        self._register_leaf_page(
            key="inventory",
            title=inventory_title,
            widget=InventoryManagementTab(current_user=self.current_user),
            parent_group=ops_group,
        )
        first_key = "accounting"

        if role == "main_admin":
            users_group = self._add_group_node("مدیریت کاربران و پرسنل")
            self._register_leaf_page(
                key="users",
                title="مدیریت کاربران",
                widget=self._build_users_tab(),
                parent_group=users_group,
            )
            self._register_leaf_page(
                key="all_staff",
                title="لیست کارمندان و وضعیت",
                widget=self._build_all_staff_overview_tab(),
                parent_group=users_group,
            )

            requests_group = self._add_group_node("درخواست‌ها")
            self._register_leaf_page(
                key="hiring_review",
                title="بررسی درخواست‌های استخدام",
                widget=self._build_hiring_review_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="deletion_review",
                title="بررسی درخواست‌های حذف",
                widget=self._build_deletion_review_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="resignation_review",
                title="بررسی درخواست‌های استعفا",
                widget=self._build_resignation_review_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="reactivation_review",
                title="بررسی درخواست‌های فعال‌سازی",
                widget=self._build_reactivation_review_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="password_reset",
                title="بازیابی رمز عبور",
                widget=self._build_password_reset_tab(),
                parent_group=requests_group,
                )

            settings_group = self._add_group_node("تنظیمات و گزارش‌ها")
            self._register_leaf_page(
                key="store_settings",
                title="فروشگاه و گزارش فعالیت",
                widget=StoreManagementTab(
                    current_user=self.current_user,
                    on_store_updated=self._on_store_name_updated,
                ),
                parent_group=settings_group,
            )

        elif role == "department_manager":
            users_group = self._add_group_node("مدیریت بخش")
            self._register_leaf_page(
                key="dept_staff",
                title="کارمندان بخش من",
                widget=self._build_my_department_staff_tab(),
                parent_group=users_group,
            )

            requests_group = self._add_group_node("درخواست‌ها")
            self._register_leaf_page(
                key="hiring_submit",
                title="ثبت درخواست استخدام",
                widget=self._build_hiring_submit_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="deletion_submit",
                title="درخواست حذف/اخراج کاربر",
                widget=self._build_deletion_submit_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="reactivation_submit",
                title="درخواست فعال‌سازی مجدد",
                widget=self._build_reactivation_submit_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="my_requests",
                title="وضعیت درخواست‌های من",
                widget=self._build_my_requests_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="dept_password_reset",
                title="درخواست‌های بازیابی رمز عبور",
                widget=self._build_manager_password_reset_tab(),
                parent_group=requests_group,
                )

        else:
            requests_group = self._add_group_node("درخواست‌ها")
            self._register_leaf_page(
                key="resignation_submit",
                title="ارسال فرم استعفا",
                widget=self._build_resignation_submit_tab(),
                parent_group=requests_group,
                )
            self._register_leaf_page(
                key="my_resignations",
                title="وضعیت استعفای من",
                widget=self._build_my_resignations_tab(),
                parent_group=requests_group,
                )


        if first_key and first_key in self._page_by_key:
            self.content_stack.setCurrentWidget(self._page_by_key[first_key])
            first_item = self._tree_item_by_key.get(first_key)
            if first_item is not None:
                self.nav_tree.setCurrentItem(first_item)

    def _on_tree_item_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if item.childCount() > 0:
            item.setExpanded(not item.isExpanded())
            return
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key and key in self._page_by_key:
            self.content_stack.setCurrentWidget(self._page_by_key[key])

    def _on_tree_current_changed(
        self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None
    ) -> None:
        if current is None or current.childCount() > 0:
            return
        key = current.data(0, Qt.ItemDataRole.UserRole)
        if key and key in self._page_by_key:
            self.content_stack.setCurrentWidget(self._page_by_key[key])

    def _toggle_theme(self) -> None:
        self.dark_mode = not self.dark_mode
        self._apply_styles()

    def _refresh_header(self) -> None:
        self.setWindowTitle(f"Shopora v1.0.1 — {self.store_name}")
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
        if self.dark_mode:
            self.theme_btn.setText("☀️ تم روشن")
            self.setStyleSheet(
                """
                QWidget {
                    background-color: #0f172a;
                    color: #e2e8f0;
                }
                QLabel#HeaderBar {
                    background-color: #1e293b;
                    color: #f8fafc;
                    border: 1px solid #334155;
                    padding: 10px 14px;
                    border-radius: 8px;
                    font-weight: bold;
                }
                QLabel#WarningBanner {
                    background-color: #451a03;
                    color: #fde68a;
                    border: 1px solid #d97706;
                    padding: 8px 12px;
                    border-radius: 6px;
                }
                QWidget#RightNavPanel {
                    background-color: #111827;
                    border: 1px solid #334155;
                    border-radius: 8px;
                }
                QLabel#NavTitle {
                    color: #93c5fd;
                    font-weight: bold;
                    padding: 4px 6px;
                }
                QTreeWidget#NavTree {
                    background-color: #111827;
                    color: #e2e8f0;
                    border: 1px solid #1e293b;
                    border-radius: 6px;
                    outline: none;
                }
                QTreeWidget#NavTree::item {
                    padding: 7px 8px;
                    border-radius: 5px;
                    margin: 1px 0px;
                }
                QTreeWidget#NavTree::item:selected {
                    background-color: #2563eb;
                    color: #ffffff;
                }
                QTreeWidget#NavTree::item:hover:!selected {
                    background-color: #1e293b;
                }
                QStackedWidget#ContentStack {
                    background-color: #0f172a;
                    border: 1px solid #334155;
                    border-radius: 8px;
                }
                QSplitter::handle {
                    background-color: #334155;
                    width: 4px;
                    margin: 0px 2px;
                    border-radius: 2px;
                }
                QSplitter::handle:hover {
                    background-color: #3b82f6;
                }
                QGroupBox {
                    background-color: #1e293b;
                    color: #f1f5f9;
                    border: 1px solid #334155;
                    border-radius: 8px;
                    margin-top: 8px;
                    padding-top: 12px;
                    font-weight: bold;
                }
                QLineEdit, QTextEdit, QComboBox,                QSpinBox {
                    padding-left: 28px;
                    padding-right: 8px;
                }
                QSpinBox::up-button {
                    subcontrol-origin: border;
                    subcontrol-position: left top;
                    width: 22px;
                    border-right: 1px solid #475569;
                    border-bottom: 1px solid #475569;
                    border-top-left-radius: 5px;
                    background-color: #1e293b;
                }
                QSpinBox::down-button {
                    subcontrol-origin: border;
                    subcontrol-position: left bottom;
                    width: 22px;
                    border-right: 1px solid #475569;
                    border-bottom-left-radius: 5px;
                    background-color: #1e293b;
                }
                QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                    background-color: #2563eb;
                }
                QSpinBox::up-arrow, QSpinBox::down-arrow {
                    width: 10px;
                    height: 8px;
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
                    background-color: #1e293b;
                    color: #e2e8f0;
                    border: 1px solid #334155;
                    border-radius: 6px;
                    gridline-color: #334155;
                }
                QHeaderView::section {
                    background-color: #0f172a;
                    color: #f8fafc;
                    border: 1px solid #334155;
                    padding: 6px;
                    font-weight: bold;
                }
                """
            )
        else:
            self.theme_btn.setText("🌙 تم تاریک")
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
                QWidget#RightNavPanel {
                    background-color: #ffffff;
                    border: 1px solid #cbd5e1;
                    border-radius: 8px;
                }
                QLabel#NavTitle {
                    color: #0f172a;
                    font-weight: bold;
                    padding: 4px 6px;
                }
                QTreeWidget#NavTree {
                    background-color: #ffffff;
                    color: #1e293b;
                    border: 1px solid #e2e8f0;
                    border-radius: 6px;
                    outline: none;
                }
                QTreeWidget#NavTree::item {
                    padding: 7px 8px;
                    border-radius: 5px;
                    margin: 1px 0px;
                }
                QTreeWidget#NavTree::item:selected {
                    background-color: #2563eb;
                    color: #ffffff;
                }
                QTreeWidget#NavTree::item:hover:!selected {
                    background-color: #eff6ff;
                }
                QStackedWidget#ContentStack {
                    background-color: #f7f9fc;
                    border: 1px solid #cbd5e1;
                    border-radius: 8px;
                }
                QSplitter::handle {
                    background-color: #cbd5e1;
                    width: 4px;
                    margin: 0px 2px;
                    border-radius: 2px;
                }
                QSplitter::handle:hover {
                    background-color: #2563eb;
                }
                QGroupBox {
                    background-color: #ffffff;
                    border: 1px solid #cbd5e1;
                    border-radius: 8px;
                    margin-top: 8px;
                    padding-top: 12px;
                    font-weight: bold;
                }
                QLineEdit, QTextEdit, QComboBox,                QSpinBox {
                    padding-left: 28px;
                    padding-right: 8px;
                }
                QSpinBox::up-button {
                    subcontrol-origin: border;
                    subcontrol-position: left top;
                    width: 22px;
                    border-right: 1px solid #cbd5e1;
                    border-bottom: 1px solid #cbd5e1;
                    border-top-left-radius: 5px;
                    background-color: #f1f5f9;
                }
                QSpinBox::down-button {
                    subcontrol-origin: border;
                    subcontrol-position: left bottom;
                    width: 22px;
                    border-right: 1px solid #cbd5e1;
                    border-bottom-left-radius: 5px;
                    background-color: #f1f5f9;
                }
                QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                    background-color: #dbeafe;
                }
                QSpinBox::up-arrow, QSpinBox::down-arrow {
                    width: 10px;
                    height: 8px;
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
                QHeaderView::section {
                    background-color: #f1f5f9;
                    color: #0f172a;
                    border: 1px solid #cbd5e1;
                    padding: 6px;
                    font-weight: bold;
                }
                """
            )

        if not hasattr(self, "_spin_arrow_filter"):
            self._spin_arrow_filter = _SpinBoxArrowPainter(dark_mode=self.dark_mode, parent=self)
        else:
            self._spin_arrow_filter.dark_mode = self.dark_mode

        for spin in self.findChildren(QSpinBox):
            spin.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
            spin.removeEventFilter(self._spin_arrow_filter)
            spin.installEventFilter(self._spin_arrow_filter)
            spin.update()

    def _build_all_staff_overview_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
                "\nحساب کاربری ساخته شد:\n"
                f"نام و نام خانوادگی: {created_user.full_name}\n"
                f"نام کاربری: {created_user.username}\n"
                "(نیازمند تغییر رمز در اولین ورود)"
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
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
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        refresh_btn = QPushButton("به‌روزرسانی وضعیت همه درخواست‌ها")
        refresh_btn.clicked.connect(self._load_my_requests_tables)
        layout.addWidget(refresh_btn, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(QLabel("درخواست‌های استخدام ثبت‌شده توسط من:"))
        self.my_hiring_table = QTableWidget(0, 5)
        self.my_hiring_table.setHorizontalHeaderLabels(
            ["شناسه", "متقاضی", "عنوان شغلی", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_hiring_table, stretch=1)

        layout.addWidget(QLabel("درخواست‌های حذف/اخراج ثبت‌شده توسط من:"))
        self.my_deletion_table = QTableWidget(0, 5)
        self.my_deletion_table.setHorizontalHeaderLabels(
            ["شناسه", "نام کاربری هدف", "دلیل", "وضعیت", "دلیل رد"]
        )
        layout.addWidget(self.my_deletion_table, stretch=1)

        layout.addWidget(QLabel("درخواست‌های فعال‌سازی مجدد ثبت‌شده توسط من:"))
        self.my_reactivation_table = QTableWidget(0, 5)
        self.my_reactivation_table.setHorizontalHeaderLabels(
            ["شناسه", "نام کاربری هدف", "دلیل", "وضعیت", "دلیل رد"]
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

    def _pr_status_label(self, status: str) -> str:
        return {
            "PENDING": "در انتظار مدیر بخش",
            "FORWARDED_TO_ADMIN": "ارسال‌شده به مدیر اصلی",
            "COMPLETED": "انجام شده",
            "REJECTED": "رد شده",
        }.get(status, status)

    def _build_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        forward_box = QGroupBox("درخواست‌های بازیابی رمز ارسال‌شده از مدیران بخش / کاربران")
        f_layout = QVBoxLayout(forward_box)

        top_bar = QHBoxLayout()
        refresh_btn = QPushButton("به‌روزرسانی لیست درخواست‌ها")
        refresh_btn.clicked.connect(self._load_admin_password_reset_queue)
        top_bar.addWidget(refresh_btn)
        top_bar.addStretch()
        f_layout.addLayout(top_bar)

        self.admin_pr_table = QTableWidget(0, 7)
        self.admin_pr_table.setHorizontalHeaderLabels([
            "شناسه", "کاربر هدف", "درخواست‌دهنده",
            "ارجاع‌دهنده / یادداشت مدیر بخش", "دلیل", "نوع درخواستی", "وضعیت",
        ])
        self.admin_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.admin_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.admin_pr_table.horizontalHeader().setStretchLastSection(True)
        f_layout.addWidget(self.admin_pr_table)

        action_bar = QHBoxLayout()
        b1 = QPushButton("تأیید و صدور رمز موقت یک‌بارمصرف")
        b1.setObjectName("PrimaryButton")
        b1.clicked.connect(self._admin_approve_pr_temp)
        b2 = QPushButton("تأیید و تعیین رمز جدید")
        b2.clicked.connect(self._admin_approve_pr_custom)
        b3 = QPushButton("رد درخواست")
        b3.setObjectName("DangerButton")
        b3.clicked.connect(self._admin_reject_pr)
        action_bar.addWidget(b1)
        action_bar.addWidget(b2)
        action_bar.addWidget(b3)
        action_bar.addStretch()
        f_layout.addLayout(action_bar)
        layout.addWidget(forward_box)

        box = QGroupBox("بازیابی مستقیم رمز عبور کاربر توسط مدیر اصلی")
        form = QFormLayout(box)
        self.pr_username = QLineEdit()
        self.pr_username.setPlaceholderText("نام کاربری کاربر مورد نظر")
        self.pr_reason = QLineEdit()
        self.pr_reason.setPlaceholderText("دلیل بازیابی رمز عبور")
        self.pr_mode = QComboBox()
        self.pr_mode.addItem("رمز موقت یک‌بارمصرف (TEMP_ONE_TIME)", "TEMP_ONE_TIME")
        self.pr_mode.addItem("تعیین رمز عبور جدید (SET_NEW_PASSWORD)", "SET_NEW_PASSWORD")
        self.pr_new_pass = QLineEdit()
        self.pr_new_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.pr_new_pass.setPlaceholderText("در صورت انتخاب حالت تعیین رمز جدید وارد شود")
        btn = QPushButton("انجام بازیابی مستقیم رمز عبور")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._do_password_reset)
        form.addRow("نام کاربری:", self.pr_username)
        form.addRow("دلیل:", self.pr_reason)
        form.addRow("حالت بازیابی:", self.pr_mode)
        form.addRow("رمز جدید:", self.pr_new_pass)
        form.addRow("", btn)
        layout.addWidget(box)

        self._load_admin_password_reset_queue()
        return tab

    def _load_admin_password_reset_queue(self) -> None:
        if not hasattr(self, "admin_pr_table"):
            return
        db = SessionLocal()
        try:
            reqs = db.query(PasswordResetRequest).order_by(PasswordResetRequest.id.desc()).all()
            users_map = {u.id: u for u in db.query(User).all()}
            self.admin_pr_table.setRowCount(0)
            for req in reqs:
                row = self.admin_pr_table.rowCount()
                self.admin_pr_table.insertRow(row)
                target_u = users_map.get(req.target_user_id)
                req_u = users_map.get(req.requester_id)
                mgr_u = users_map.get(req.manager_reviewed_by_id) if req.manager_reviewed_by_id else None
                mgr_info = ""
                if mgr_u:
                    mgr_info = f"{mgr_u.full_name}: {req.manager_note or ''}".strip(": ")
                elif req.status == "REJECTED" and req.rejection_reason:
                    mgr_info = f"دلیل رد: {req.rejection_reason}"
                vals = [
                    str(req.id),
                    target_u.username if target_u else str(req.target_user_id),
                    req_u.full_name if req_u else str(req.requester_id),
                    mgr_info or "—",
                    req.reason,
                    req.reset_mode or "TEMP_ONE_TIME",
                    self._pr_status_label(req.status),
                ]
                for col, val in enumerate(vals):
                    self.admin_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _admin_approve_pr_temp(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, temp_pass = review_password_reset_request(
                db, admin=admin, request_id=req_id, approve=True, mode="TEMP_ONE_TIME"
            )
            QMessageBox.information(self, "تأیید و صدور رمز موقت", f"درخواست #{req.id} تأیید شد.\n\nرمز موقت:\n{temp_pass}")
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _admin_approve_pr_custom(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        new_pw, ok = QInputDialog.getText(
            self, "تعیین رمز عبور جدید", "رمز عبور جدید (حداقل ۶ کاراکتر):", QLineEdit.EchoMode.Password
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, _ = review_password_reset_request(
                db, admin=admin, request_id=req_id, approve=True, mode="SET_NEW_PASSWORD", new_password=new_pw
            )
            QMessageBox.information(self, "تأیید شد", f"درخواست #{req.id} تأیید و رمز جدید اعمال شد.")
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _admin_reject_pr(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        reason, ok = QInputDialog.getText(self, "رد درخواست", "دلیل رد درخواست را وارد کنید:")
        if not ok:
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, _ = review_password_reset_request(
                db, admin=admin, request_id=req_id, approve=False, rejection_reason=reason
            )
            QMessageBox.information(self, "رد شد", f"درخواست #{req.id} رد شد.")
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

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
                new_password=self.pr_new_pass.text() or None,
            )
            if temp_pass:
                QMessageBox.information(
                    self, "رمز موقت صادر شد",
                    f"رمز موقت یک‌بارمصرف برای کاربر «{self.pr_username.text().strip()}»:\n\n{temp_pass}",
                )
            else:
                QMessageBox.information(self, "انجام شد", "رمز عبور جدید با موفقیت ثبت شد.")
            self.pr_username.clear()
            self.pr_reason.clear()
            self.pr_new_pass.clear()
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا در بازیابی رمز عبور", str(exc))
        finally:
            db.close()

    def _build_manager_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        submit_box = QGroupBox("ثبت درخواست بازیابی رمز عبور و ارسال به مدیر اصلی")
        form = QFormLayout(submit_box)
        self.mgr_pr_target = QLineEdit()
        self.mgr_pr_target.setText(self.current_user.username)
        self.mgr_pr_target.setPlaceholderText("نام کاربری (خودتان یا کارمند بخش)")
        self.mgr_pr_mode = QComboBox()
        self.mgr_pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.mgr_pr_mode.addItem("تعیین رمز جدید", "SET_NEW_PASSWORD")
        self.mgr_pr_reason = QLineEdit()
        self.mgr_pr_reason.setPlaceholderText("دلیل درخواست بازیابی رمز عبور")
        self.mgr_pr_note = QLineEdit()
        self.mgr_pr_note.setPlaceholderText("توضیح / تأیید مدیر بخش برای مدیر اصلی")
        send_btn = QPushButton("ارسال درخواست به مدیر اصلی")
        send_btn.setObjectName("PrimaryButton")
        send_btn.clicked.connect(self._submit_manager_pr_request)
        form.addRow("نام کاربری هدف:", self.mgr_pr_target)
        form.addRow("نوع بازیابی:", self.mgr_pr_mode)
        form.addRow("دلیل:", self.mgr_pr_reason)
        form.addRow("توضیح مدیر بخش:", self.mgr_pr_note)
        form.addRow("", send_btn)
        layout.addWidget(submit_box)

        queue_box = QGroupBox("درخواست‌های بازیابی رمز (دریافتی از کارمندان و ثبت‌شده توسط شما)")
        q_layout = QVBoxLayout(queue_box)
        q_top = QHBoxLayout()
        q_refresh = QPushButton("به‌روزرسانی لیست")
        q_refresh.clicked.connect(self._load_manager_password_reset_table)
        q_top.addWidget(q_refresh)
        q_top.addStretch()
        q_layout.addLayout(q_top)

        self.mgr_pr_table = QTableWidget(0, 6)
        self.mgr_pr_table.setHorizontalHeaderLabels([
            "شناسه", "کاربر هدف", "درخواست‌دهنده", "دلیل", "وضعیت", "توضیح / دلیل رد",
        ])
        self.mgr_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mgr_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mgr_pr_table.horizontalHeader().setStretchLastSection(True)
        q_layout.addWidget(self.mgr_pr_table)

        q_actions = QHBoxLayout()
        fwd_btn = QPushButton("تأیید و ارسال به مدیر اصلی")
        fwd_btn.setObjectName("PrimaryButton")
        fwd_btn.clicked.connect(self._forward_selected_pr_to_admin)
        rej_btn = QPushButton("رد درخواست")
        rej_btn.setObjectName("DangerButton")
        rej_btn.clicked.connect(self._reject_selected_pr_by_manager)
        q_actions.addWidget(fwd_btn)
        q_actions.addWidget(rej_btn)
        q_actions.addStretch()
        q_layout.addLayout(q_actions)
        layout.addWidget(queue_box)

        self._load_manager_password_reset_table()
        return tab

    def _submit_manager_pr_request(self) -> None:
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_password_reset_request(
                db,
                requester=mgr,
                target_username=self.mgr_pr_target.text(),
                reason=self.mgr_pr_reason.text(),
                requested_mode=self.mgr_pr_mode.currentData(),
                manager_note=self.mgr_pr_note.text() or None,
            )
            QMessageBox.information(self, "ارسال شد", f"درخواست بازیابی رمز عبور #{req.id} به مدیر اصلی ارسال شد.")
            self.mgr_pr_reason.clear()
            self.mgr_pr_note.clear()
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _load_manager_password_reset_table(self) -> None:
        if not hasattr(self, "mgr_pr_table"):
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            users_map = {u.id: u for u in db.query(User).all()}
            dept_ids = {
                u.id for u in users_map.values()
                if mgr and mgr.department and u.department == mgr.department
            }
            reqs = db.query(PasswordResetRequest).order_by(PasswordResetRequest.id.desc()).all()
            self.mgr_pr_table.setRowCount(0)
            for req in reqs:
                involved = (
                    req.requester_id == self.current_user.id
                    or req.target_user_id == self.current_user.id
                    or req.requester_id in dept_ids
                    or req.target_user_id in dept_ids
                )
                if not involved:
                    continue
                row = self.mgr_pr_table.rowCount()
                self.mgr_pr_table.insertRow(row)
                target_u = users_map.get(req.target_user_id)
                req_u = users_map.get(req.requester_id)
                extra = req.rejection_reason or req.manager_note or "—"
                vals = [
                    str(req.id),
                    target_u.username if target_u else str(req.target_user_id),
                    req_u.full_name if req_u else str(req.requester_id),
                    req.reason,
                    self._pr_status_label(req.status),
                    extra,
                ]
                for col, val in enumerate(vals):
                    self.mgr_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _forward_selected_pr_to_admin(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        note, ok = QInputDialog.getText(
            self, "ارسال به مدیر اصلی", "توضیح یا تأیید خود را وارد کنید:",
            text="تأیید هویت کاربر توسط مدیر بخش و ارجاع به مدیر اصلی",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(db, manager=mgr, request_id=req_id, approve=True, note_or_reason=note)
            QMessageBox.information(self, "ارسال شد", f"درخواست #{req_id} به مدیر اصلی ارجاع شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _reject_selected_pr_by_manager(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        reason, ok = QInputDialog.getText(self, "رد درخواست", "دلیل رد درخواست را وارد کنید:")
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(db, manager=mgr, request_id=req_id, approve=False, note_or_reason=reason)
            QMessageBox.information(self, "رد شد", f"درخواست #{req_id} رد شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()




    def _pr_status_label(self, status: str) -> str:
        mapping = {
            "PENDING": "در انتظار مدیر بخش",
            "FORWARDED_TO_ADMIN": "ارسال‌شده به مدیر اصلی",
            "COMPLETED": "انجام شده",
            "REJECTED": "رد شده",
        }
        return mapping.get(status, status)

    def _build_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        forward_box = QGroupBox("درخواست‌های بازیابی رمز ارسال‌شده از مدیران بخش / کاربران")
        f_layout = QVBoxLayout(forward_box)

        top_bar = QHBoxLayout()
        refresh_btn = QPushButton("به‌روزرسانی لیست درخواست‌ها")
        refresh_btn.clicked.connect(self._load_admin_password_reset_queue)
        top_bar.addWidget(refresh_btn)
        top_bar.addStretch()
        f_layout.addLayout(top_bar)

        self.admin_pr_table = QTableWidget(0, 7)
        self.admin_pr_table.setHorizontalHeaderLabels([
            "شناسه",
            "کاربر هدف",
            "درخواست‌دهنده",
            "ارجاع‌دهنده / یادداشت مدیر بخش",
            "دلیل",
            "نوع درخواستی",
            "وضعیت",
        ])
        self.admin_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.admin_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.admin_pr_table.horizontalHeader().setStretchLastSection(True)
        f_layout.addWidget(self.admin_pr_table)

        action_bar = QHBoxLayout()
        approve_temp_btn = QPushButton("تأیید و صدور رمز موقت یک‌بارمصرف")
        approve_temp_btn.setObjectName("PrimaryButton")
        approve_temp_btn.clicked.connect(self._admin_approve_pr_temp)

        approve_set_btn = QPushButton("تأیید و تعیین رمز جدید")
        approve_set_btn.clicked.connect(self._admin_approve_pr_custom)

        reject_pr_btn = QPushButton("رد درخواست")
        reject_pr_btn.setObjectName("DangerButton")
        reject_pr_btn.clicked.connect(self._admin_reject_pr)

        action_bar.addWidget(approve_temp_btn)
        action_bar.addWidget(approve_set_btn)
        action_bar.addWidget(reject_pr_btn)
        action_bar.addStretch()
        f_layout.addLayout(action_bar)
        layout.addWidget(forward_box)

        box = QGroupBox("بازیابی مستقیم رمز عبور کاربر توسط مدیر اصلی")
        form = QFormLayout(box)

        self.pr_username = QLineEdit()
        self.pr_username.setPlaceholderText("نام کاربری کاربر مورد نظر")

        self.pr_reason = QLineEdit()
        self.pr_reason.setPlaceholderText("دلیل بازیابی رمز عبور")

        self.pr_mode = QComboBox()
        self.pr_mode.addItem("رمز موقت یک‌بارمصرف (TEMP_ONE_TIME)", "TEMP_ONE_TIME")
        self.pr_mode.addItem("تعیین رمز عبور جدید (SET_NEW_PASSWORD)", "SET_NEW_PASSWORD")

        self.pr_new_pass = QLineEdit()
        self.pr_new_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.pr_new_pass.setPlaceholderText("در صورت انتخاب حالت تعیین رمز جدید وارد شود")

        btn = QPushButton("انجام بازیابی مستقیم رمز عبور")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._do_password_reset)

        form.addRow("نام کاربری:", self.pr_username)
        form.addRow("دلیل:", self.pr_reason)
        form.addRow("حالت بازیابی:", self.pr_mode)
        form.addRow("رمز جدید:", self.pr_new_pass)
        form.addRow("", btn)
        layout.addWidget(box)

        self._load_admin_password_reset_queue()
        return tab

    def _load_admin_password_reset_queue(self) -> None:
        if not hasattr(self, "admin_pr_table"):
            return
        db = SessionLocal()
        try:
            reqs = (
                db.query(PasswordResetRequest)
                .order_by(PasswordResetRequest.id.desc())
                .all()
            )
            users_map = {u.id: u for u in db.query(User).all()}
            self.admin_pr_table.setRowCount(0)
            for req in reqs:
                row = self.admin_pr_table.rowCount()
                self.admin_pr_table.insertRow(row)
                target_u = users_map.get(req.target_user_id)
                req_u = users_map.get(req.requester_id)
                mgr_u = users_map.get(req.manager_reviewed_by_id) if req.manager_reviewed_by_id else None
                mgr_info = ""
                if mgr_u:
                    mgr_info = f"{mgr_u.full_name}: {req.manager_note or ''}".strip(": ")
                elif req.status == "REJECTED" and req.rejection_reason:
                    mgr_info = f"دلیل رد: {req.rejection_reason}"

                vals = [
                    str(req.id),
                    target_u.username if target_u else str(req.target_user_id),
                    req_u.full_name if req_u else str(req.requester_id),
                    mgr_info or "—",
                    req.reason,
                    req.reset_mode or "TEMP_ONE_TIME",
                    self._pr_status_label(req.status),
                ]
                for col, val in enumerate(vals):
                    self.admin_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _admin_approve_pr_temp(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را از جدول انتخاب کنید.")
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, temp_pass = review_password_reset_request(
                db,
                admin=admin,
                request_id=req_id,
                approve=True,
                mode="TEMP_ONE_TIME",
            )
            QMessageBox.information(
                self,
                "تأیید و صدور رمز موقت",
                f"درخواست #{req.id} تأیید شد.\n\nرمز موقت یک‌بارمصرف:\n{temp_pass}",
            )
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _admin_approve_pr_custom(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را از جدول انتخاب کنید.")
            return
        new_pw, ok = QInputDialog.getText(
            self,
            "تعیین رمز عبور جدید",
            "رمز عبور جدید (حداقل ۶ کاراکتر) را وارد کنید:",
            QLineEdit.EchoMode.Password,
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, _ = review_password_reset_request(
                db,
                admin=admin,
                request_id=req_id,
                approve=True,
                mode="SET_NEW_PASSWORD",
                new_password=new_pw,
            )
            QMessageBox.information(
                self,
                "تأیید و اعمال رمز جدید",
                f"درخواست #{req.id} تأیید شد و رمز عبور جدید روی حساب کاربر اعمال گردید.",
            )
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _admin_reject_pr(self) -> None:
        req_id = self._selected_row_id(self.admin_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را از جدول انتخاب کنید.")
            return
        reason, ok = QInputDialog.getText(
            self,
            "رد درخواست بازیابی رمز عبور",
            "دلیل رد درخواست را وارد کنید:",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            admin = db.query(User).filter(User.id == self.current_user.id).first()
            req, _ = review_password_reset_request(
                db,
                admin=admin,
                request_id=req_id,
                approve=False,
                rejection_reason=reason,
            )
            QMessageBox.information(self, "رد شد", f"درخواست #{req.id} رد شد.")
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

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
                new_password=self.pr_new_pass.text() or None,
            )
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
            self._load_admin_password_reset_queue()
        except Exception as exc:
            QMessageBox.warning(self, "خطا در بازیابی رمز عبور", str(exc))
        finally:
            db.close()

    def _build_manager_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        submit_box = QGroupBox("ثبت درخواست بازیابی رمز عبور و ارسال به مدیر اصلی")
        form = QFormLayout(submit_box)

        self.mgr_pr_target = QLineEdit()
        self.mgr_pr_target.setText(self.current_user.username)
        self.mgr_pr_target.setPlaceholderText("نام کاربری (خودتان یا کارمند بخش)")

        self.mgr_pr_mode = QComboBox()
        self.mgr_pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.mgr_pr_mode.addItem("تعیین رمز جدید", "SET_NEW_PASSWORD")

        self.mgr_pr_reason = QLineEdit()
        self.mgr_pr_reason.setPlaceholderText("دلیل درخواست بازیابی رمز عبور")

        self.mgr_pr_note = QLineEdit()
        self.mgr_pr_note.setPlaceholderText("توضیح / تأیید مدیر بخش برای مدیر اصلی")

        send_btn = QPushButton("ارسال درخواست به مدیر اصلی")
        send_btn.setObjectName("PrimaryButton")
        send_btn.clicked.connect(self._submit_manager_pr_request)

        form.addRow("نام کاربری هدف:", self.mgr_pr_target)
        form.addRow("نوع بازیابی:", self.mgr_pr_mode)
        form.addRow("دلیل:", self.mgr_pr_reason)
        form.addRow("توضیح مدیر بخش:", self.mgr_pr_note)
        form.addRow("", send_btn)
        layout.addWidget(submit_box)

        queue_box = QGroupBox("درخواست‌های بازیابی رمز (دریافتی از کارمندان و ثبت‌شده توسط شما)")
        q_layout = QVBoxLayout(queue_box)

        q_top = QHBoxLayout()
        q_refresh = QPushButton("به‌روزرسانی لیست")
        q_refresh.clicked.connect(self._load_manager_password_reset_table)
        q_top.addWidget(q_refresh)
        q_top.addStretch()
        q_layout.addLayout(q_top)

        self.mgr_pr_table = QTableWidget(0, 6)
        self.mgr_pr_table.setHorizontalHeaderLabels([
            "شناسه",
            "کاربر هدف",
            "درخواست‌دهنده",
            "دلیل",
            "وضعیت",
            "توضیح / دلیل رد",
        ])
        self.mgr_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mgr_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mgr_pr_table.horizontalHeader().setStretchLastSection(True)
        q_layout.addWidget(self.mgr_pr_table)

        q_actions = QHBoxLayout()
        fwd_btn = QPushButton("تأیید و ارسال به مدیر اصلی")
        fwd_btn.setObjectName("PrimaryButton")
        fwd_btn.clicked.connect(self._forward_selected_pr_to_admin)

        rej_btn = QPushButton("رد درخواست")
        rej_btn.setObjectName("DangerButton")
        rej_btn.clicked.connect(self._reject_selected_pr_by_manager)

        q_actions.addWidget(fwd_btn)
        q_actions.addWidget(rej_btn)
        q_actions.addStretch()
        q_layout.addLayout(q_actions)
        layout.addWidget(queue_box)

        self._load_manager_password_reset_table()
        return tab

    def _submit_manager_pr_request(self) -> None:
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_password_reset_request(
                db,
                requester=mgr,
                target_username=self.mgr_pr_target.text(),
                reason=self.mgr_pr_reason.text(),
                requested_mode=self.mgr_pr_mode.currentData(),
                manager_note=self.mgr_pr_note.text() or None,
            )
            QMessageBox.information(
                self,
                "ارسال شد",
                f"درخواست بازیابی رمز عبور #{req.id} برای بررسی نهایی به مدیر اصلی ارسال شد.",
            )
            self.mgr_pr_reason.clear()
            self.mgr_pr_note.clear()
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _load_manager_password_reset_table(self) -> None:
        if not hasattr(self, "mgr_pr_table"):
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            users_map = {u.id: u for u in db.query(User).all()}
            dept_user_ids = {
                u.id for u in users_map.values()
                if mgr and mgr.department and u.department == mgr.department
            }
            reqs = (
                db.query(PasswordResetRequest)
                .order_by(PasswordResetRequest.id.desc())
                .all()
            )
            self.mgr_pr_table.setRowCount(0)
            for req in reqs:
                involved = (
                    req.requester_id == self.current_user.id
                    or req.target_user_id == self.current_user.id
                    or req.requester_id in dept_user_ids
                    or req.target_user_id in dept_user_ids
                )
                if not involved:
                    continue
                row = self.mgr_pr_table.rowCount()
                self.mgr_pr_table.insertRow(row)
                target_u = users_map.get(req.target_user_id)
                req_u = users_map.get(req.requester_id)
                extra = req.rejection_reason or req.manager_note or "—"
                vals = [
                    str(req.id),
                    target_u.username if target_u else str(req.target_user_id),
                    req_u.full_name if req_u else str(req.requester_id),
                    req.reason,
                    self._pr_status_label(req.status),
                    extra,
                ]
                for col, val in enumerate(vals):
                    self.mgr_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _forward_selected_pr_to_admin(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        note, ok = QInputDialog.getText(
            self,
            "ارسال به مدیر اصلی",
            "توضیح یا تأیید خود را برای مدیر اصلی وارد کنید:",
            text="تأیید هویت کاربر توسط مدیر بخش و ارجاع به مدیر اصلی",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(
                db,
                manager=mgr,
                request_id=req_id,
                approve=True,
                note_or_reason=note,
            )
            QMessageBox.information(self, "ارسال شد", f"درخواست #{req_id} به مدیر اصلی ارجاع داده شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _reject_selected_pr_by_manager(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        reason, ok = QInputDialog.getText(
            self,
            "رد درخواست بازیابی رمز عبور",
            "دلیل رد درخواست را وارد کنید:",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(
                db,
                manager=mgr,
                request_id=req_id,
                approve=False,
                note_or_reason=reason,
            )
            QMessageBox.information(self, "رد شد", f"درخواست #{req_id} رد شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _build_staff_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        box = QGroupBox("ارسال درخواست بازیابی رمز عبور به مدیر بخش")
        form = QFormLayout(box)

        self.staff_pr_mode = QComboBox()
        self.staff_pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.staff_pr_mode.addItem("تعیین رمز جدید توسط مدیر اصلی", "SET_NEW_PASSWORD")

        self.staff_pr_reason = QLineEdit()
        self.staff_pr_reason.setPlaceholderText("دلیل فراموشی یا نیاز به بازیابی رمز عبور")

        btn = QPushButton("ارسال درخواست به مدیر بخش")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._submit_staff_pr_request)

        form.addRow("نوع بازیابی:", self.staff_pr_mode)
        form.addRow("دلیل:", self.staff_pr_reason)
        form.addRow("", btn)
        layout.addWidget(box)

        hist_box = QGroupBox("وضعیت درخواست‌های بازیابی رمز عبور من")
        h_layout = QVBoxLayout(hist_box)
        self.staff_pr_table = QTableWidget(0, 4)
        self.staff_pr_table.setHorizontalHeaderLabels([
            "شناسه",
            "دلیل",
            "وضعیت",
            "توضیح / دلیل رد",
        ])
        self.staff_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.staff_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.staff_pr_table.horizontalHeader().setStretchLastSection(True)
        h_layout.addWidget(self.staff_pr_table)
        layout.addWidget(hist_box)

        self._load_staff_password_reset_table()
        return tab

    def _submit_staff_pr_request(self) -> None:
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_password_reset_request(
                db,
                requester=user,
                target_username=user.username,
                reason=self.staff_pr_reason.text(),
                requested_mode=self.staff_pr_mode.currentData(),
            )
            QMessageBox.information(
                self,
                "ثبت شد",
                f"درخواست بازیابی رمز عبور #{req.id} برای بررسی و ارجاع به مدیر بخش ارسال شد.",
            )
            self.staff_pr_reason.clear()
            self._load_staff_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _load_staff_password_reset_table(self) -> None:
        if not hasattr(self, "staff_pr_table"):
            return
        db = SessionLocal()
        try:
            reqs = (
                db.query(PasswordResetRequest)
                .filter(
                    (PasswordResetRequest.requester_id == self.current_user.id)
                    | (PasswordResetRequest.target_user_id == self.current_user.id)
                )
                .order_by(PasswordResetRequest.id.desc())
                .all()
            )
            self.staff_pr_table.setRowCount(0)
            for req in reqs:
                row = self.staff_pr_table.rowCount()
                self.staff_pr_table.insertRow(row)
                extra = req.rejection_reason or req.manager_note or "—"
                vals = [
                    str(req.id),
                    req.reason,
                    self._pr_status_label(req.status),
                    extra,
                ]
                for col, val in enumerate(vals):
                    self.staff_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _build_manager_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        submit_box = QGroupBox("ثبت درخواست بازیابی رمز عبور و ارسال به مدیر اصلی")
        form = QFormLayout(submit_box)

        self.mgr_pr_target = QLineEdit()
        self.mgr_pr_target.setText(self.current_user.username)
        self.mgr_pr_target.setPlaceholderText("نام کاربری (خودتان یا کارمند بخش)")

        self.mgr_pr_mode = QComboBox()
        self.mgr_pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.mgr_pr_mode.addItem("تعیین رمز جدید", "SET_NEW_PASSWORD")

        self.mgr_pr_reason = QLineEdit()
        self.mgr_pr_reason.setPlaceholderText("دلیل درخواست بازیابی رمز عبور")

        self.mgr_pr_note = QLineEdit()
        self.mgr_pr_note.setPlaceholderText("توضیح / تأیید مدیر بخش برای مدیر اصلی")

        send_btn = QPushButton("ارسال درخواست به مدیر اصلی")
        send_btn.setObjectName("PrimaryButton")
        send_btn.clicked.connect(self._submit_manager_pr_request)

        form.addRow("نام کاربری هدف:", self.mgr_pr_target)
        form.addRow("نوع بازیابی:", self.mgr_pr_mode)
        form.addRow("دلیل:", self.mgr_pr_reason)
        form.addRow("توضیح مدیر بخش:", self.mgr_pr_note)
        form.addRow("", send_btn)
        layout.addWidget(submit_box)

        queue_box = QGroupBox("درخواست‌های بازیابی رمز (دریافتی از کارمندان و ثبت‌شده توسط شما)")
        q_layout = QVBoxLayout(queue_box)

        q_top = QHBoxLayout()
        q_refresh = QPushButton("به‌روزرسانی لیست")
        q_refresh.clicked.connect(self._load_manager_password_reset_table)
        q_top.addWidget(q_refresh)
        q_top.addStretch()
        q_layout.addLayout(q_top)

        self.mgr_pr_table = QTableWidget(0, 6)
        self.mgr_pr_table.setHorizontalHeaderLabels([
            "شناسه",
            "کاربر هدف",
            "درخواست‌دهنده",
            "دلیل",
            "وضعیت",
            "توضیح / دلیل رد",
        ])
        self.mgr_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mgr_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mgr_pr_table.horizontalHeader().setStretchLastSection(True)
        q_layout.addWidget(self.mgr_pr_table)

        q_actions = QHBoxLayout()
        fwd_btn = QPushButton("تأیید و ارسال به مدیر اصلی")
        fwd_btn.setObjectName("PrimaryButton")
        fwd_btn.clicked.connect(self._forward_selected_pr_to_admin)

        rej_btn = QPushButton("رد درخواست")
        rej_btn.setObjectName("DangerButton")
        rej_btn.clicked.connect(self._reject_selected_pr_by_manager)

        q_actions.addWidget(fwd_btn)
        q_actions.addWidget(rej_btn)
        q_actions.addStretch()
        q_layout.addLayout(q_actions)
        layout.addWidget(queue_box)

        self._load_manager_password_reset_table()
        return tab

    def _submit_manager_pr_request(self) -> None:
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_password_reset_request(
                db,
                requester=mgr,
                target_username=self.mgr_pr_target.text(),
                reason=self.mgr_pr_reason.text(),
                requested_mode=self.mgr_pr_mode.currentData(),
                manager_note=self.mgr_pr_note.text() or None,
            )
            QMessageBox.information(
                self,
                "ارسال شد",
                f"درخواست بازیابی رمز عبور #{req.id} برای بررسی نهایی به مدیر اصلی ارسال شد.",
            )
            self.mgr_pr_reason.clear()
            self.mgr_pr_note.clear()
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _load_manager_password_reset_table(self) -> None:
        if not hasattr(self, "mgr_pr_table"):
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            users_map = {u.id: u for u in db.query(User).all()}
            dept_user_ids = {
                u.id for u in users_map.values()
                if mgr and mgr.department and u.department == mgr.department
            }
            reqs = (
                db.query(PasswordResetRequest)
                .order_by(PasswordResetRequest.id.desc())
                .all()
            )
            self.mgr_pr_table.setRowCount(0)
            for req in reqs:
                involved = (
                    req.requester_id == self.current_user.id
                    or req.target_user_id == self.current_user.id
                    or req.requester_id in dept_user_ids
                    or req.target_user_id in dept_user_ids
                )
                if not involved:
                    continue
                row = self.mgr_pr_table.rowCount()
                self.mgr_pr_table.insertRow(row)
                target_u = users_map.get(req.target_user_id)
                req_u = users_map.get(req.requester_id)
                extra = req.rejection_reason or req.manager_note or "—"
                vals = [
                    str(req.id),
                    target_u.username if target_u else str(req.target_user_id),
                    req_u.full_name if req_u else str(req.requester_id),
                    req.reason,
                    self._pr_status_label(req.status),
                    extra,
                ]
                for col, val in enumerate(vals):
                    self.mgr_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _forward_selected_pr_to_admin(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        note, ok = QInputDialog.getText(
            self,
            "ارسال به مدیر اصلی",
            "توضیح یا تأیید خود را برای مدیر اصلی وارد کنید:",
            text="تأیید هویت کاربر توسط مدیر بخش و ارجاع به مدیر اصلی",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(
                db,
                manager=mgr,
                request_id=req_id,
                approve=True,
                note_or_reason=note,
            )
            QMessageBox.information(self, "ارسال شد", f"درخواست #{req_id} به مدیر اصلی ارجاع داده شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _reject_selected_pr_by_manager(self) -> None:
        req_id = self._selected_row_id(self.mgr_pr_table)
        if req_id is None:
            QMessageBox.warning(self, "انتخاب درخواست", "ابتدا یک درخواست را انتخاب کنید.")
            return
        reason, ok = QInputDialog.getText(
            self,
            "رد درخواست بازیابی رمز عبور",
            "دلیل رد درخواست را وارد کنید:",
        )
        if not ok:
            return
        db = SessionLocal()
        try:
            mgr = db.query(User).filter(User.id == self.current_user.id).first()
            forward_password_reset_request(
                db,
                manager=mgr,
                request_id=req_id,
                approve=False,
                note_or_reason=reason,
            )
            QMessageBox.information(self, "رد شد", f"درخواست #{req_id} رد شد.")
            self._load_manager_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _build_staff_password_reset_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        box = QGroupBox("ارسال درخواست بازیابی رمز عبور به مدیر بخش")
        form = QFormLayout(box)

        self.staff_pr_mode = QComboBox()
        self.staff_pr_mode.addItem("رمز موقت یک‌بارمصرف", "TEMP_ONE_TIME")
        self.staff_pr_mode.addItem("تعیین رمز جدید توسط مدیر اصلی", "SET_NEW_PASSWORD")

        self.staff_pr_reason = QLineEdit()
        self.staff_pr_reason.setPlaceholderText("دلیل فراموشی یا نیاز به بازیابی رمز عبور")

        btn = QPushButton("ارسال درخواست به مدیر بخش")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self._submit_staff_pr_request)

        form.addRow("نوع بازیابی:", self.staff_pr_mode)
        form.addRow("دلیل:", self.staff_pr_reason)
        form.addRow("", btn)
        layout.addWidget(box)

        hist_box = QGroupBox("وضعیت درخواست‌های بازیابی رمز عبور من")
        h_layout = QVBoxLayout(hist_box)
        self.staff_pr_table = QTableWidget(0, 4)
        self.staff_pr_table.setHorizontalHeaderLabels([
            "شناسه",
            "دلیل",
            "وضعیت",
            "توضیح / دلیل رد",
        ])
        self.staff_pr_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.staff_pr_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.staff_pr_table.horizontalHeader().setStretchLastSection(True)
        h_layout.addWidget(self.staff_pr_table)
        layout.addWidget(hist_box)

        self._load_staff_password_reset_table()
        return tab

    def _submit_staff_pr_request(self) -> None:
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == self.current_user.id).first()
            req = submit_password_reset_request(
                db,
                requester=user,
                target_username=user.username,
                reason=self.staff_pr_reason.text(),
                requested_mode=self.staff_pr_mode.currentData(),
            )
            QMessageBox.information(
                self,
                "ثبت شد",
                f"درخواست بازیابی رمز عبور #{req.id} برای بررسی و ارجاع به مدیر بخش ارسال شد.",
            )
            self.staff_pr_reason.clear()
            self._load_staff_password_reset_table()
        except Exception as exc:
            QMessageBox.warning(self, "خطا", str(exc))
        finally:
            db.close()

    def _load_staff_password_reset_table(self) -> None:
        if not hasattr(self, "staff_pr_table"):
            return
        db = SessionLocal()
        try:
            reqs = (
                db.query(PasswordResetRequest)
                .filter(
                    (PasswordResetRequest.requester_id == self.current_user.id)
                    | (PasswordResetRequest.target_user_id == self.current_user.id)
                )
                .order_by(PasswordResetRequest.id.desc())
                .all()
            )
            self.staff_pr_table.setRowCount(0)
            for req in reqs:
                row = self.staff_pr_table.rowCount()
                self.staff_pr_table.insertRow(row)
                extra = req.rejection_reason or req.manager_note or "—"
                vals = [
                    str(req.id),
                    req.reason,
                    self._pr_status_label(req.status),
                    extra,
                ]
                for col, val in enumerate(vals):
                    self.staff_pr_table.setItem(row, col, QTableWidgetItem(val))
        finally:
            db.close()

    def _open_change_password_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("تغییر رمز عبور")
        dlg.setMinimumWidth(360)
        layout = QFormLayout(dlg)

        cur_inp = QLineEdit(dlg)
        cur_inp.setEchoMode(QLineEdit.EchoMode.Password)
        cur_inp.setPlaceholderText("رمز عبور فعلی یا رمز موقت")

        new_inp = QLineEdit(dlg)
        new_inp.setEchoMode(QLineEdit.EchoMode.Password)
        new_inp.setPlaceholderText("رمز عبور جدید (حداقل ۶ کاراکتر)")

        conf_inp = QLineEdit(dlg)
        conf_inp.setEchoMode(QLineEdit.EchoMode.Password)
        conf_inp.setPlaceholderText("تکرار رمز عبور جدید")

        save_btn = QPushButton("ثبت رمز عبور جدید")
        save_btn.setObjectName("PrimaryButton")

        def _submit() -> None:
            if new_inp.text() != conf_inp.text():
                QMessageBox.warning(dlg, "عدم تطابق", "رمز عبور جدید و تکرار آن یکسان نیستند.")
                return
            db = SessionLocal()
            try:
                updated = change_user_password(
                    db,
                    user_id=self.current_user.id,
                    current_password=cur_inp.text(),
                    new_password=new_inp.text(),
                )
                self.current_user = updated
                QMessageBox.information(dlg, "موفق", "رمز عبور شما با موفقیت تغییر کرد و دائمی شد.")
                dlg.accept()
            except Exception as exc:
                QMessageBox.warning(dlg, "خطا", str(exc))
            finally:
                db.close()

        save_btn.clicked.connect(_submit)
        layout.addRow("رمز فعلی / موقت:", cur_inp)
        layout.addRow("رمز جدید:", new_inp)
        layout.addRow("تکرار رمز جدید:", conf_inp)
        layout.addRow("", save_btn)
        dlg.exec()
