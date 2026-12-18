"""Shopora application entry point."""

import sys

from PySide6.QtWidgets import QApplication, QWidget

import src.shopora.db.models  # noqa: F401
from src.shopora.db.models import Store
from src.shopora.db.session import Base, SessionLocal, engine, ensure_product_barcode_column
from src.shopora.modules.auth_users.dashboard_view import MainDashboardWindow
from src.shopora.modules.auth_users.login_view import LoginWindow
from src.shopora.modules.setup.service import is_setup_completed
from src.shopora.modules.setup.wizard_view import SetupWizardWindow


def _get_active_store_name() -> str:
    db = SessionLocal()
    try:
        store = db.query(Store).first()
        return store.name if store else "فروشگاه ثبت‌شده"
    finally:
        db.close()


def main() -> None:
    ensure_product_barcode_column()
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
        dash = MainDashboardWindow(
            store_name=store_name,
            current_user=user,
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