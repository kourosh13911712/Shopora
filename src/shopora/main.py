"""Shopora application entry point."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

import src.shopora.db.models  # noqa: F401
from src.shopora.db.session import Base, SessionLocal, engine
from src.shopora.modules.auth_users.login_view import LoginWindow
from src.shopora.modules.setup.service import is_setup_completed
from src.shopora.modules.setup.wizard_view import SetupWizardWindow


class PlaceholderMainWindow(QWidget):
    """Temporary landing window after login succeeds."""

    def __init__(self, store_name: str, username: str, role: str) -> None:
        super().__init__()
        self.setWindowTitle("Shopora — داشبورد اصلی")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(540, 320)

        layout = QVBoxLayout(self)
        label = QLabel(
            f"خوش آمدید!\n\n"
            f"فروشگاه فعال: {store_name}\n"
            f"کاربر واردشده: {username}\n"
            f"نقش: {role}\n\n"
            "ورود به سیستم با موفقیت انجام شد."
        )
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)


def _get_active_store_name() -> str:
    from src.shopora.db.models import Store

    db = SessionLocal()
    try:
        store = db.query(Store).first()
        return store.name if store else "فروشگاه ثبت‌شده"
    finally:
        db.close()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    app = QApplication(sys.argv)

    db = SessionLocal()
    try:
        already_configured = is_setup_completed(db)
    finally:
        db.close()

    holder: dict[str, QWidget] = {}

    def open_login_window(store=None, admin_user=None) -> None:
        login_win = LoginWindow(on_login_success=open_dashboard)
        holder["login"] = login_win
        login_win.show()

    def open_dashboard(user) -> None:
        store_name = _get_active_store_name()
        dash = PlaceholderMainWindow(
            store_name=store_name,
            username=user.username,
            role=user.role,
        )
        holder["dashboard"] = dash
        dash.show()

    if not already_configured:
        wizard = SetupWizardWindow(on_completed=open_login_window)
        holder["wizard"] = wizard
        wizard.show()
    else:
        open_login_window()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()