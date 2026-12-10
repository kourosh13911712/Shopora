"""Shopora application entry point."""

import sys
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from src.shopora.db.session import Base, SessionLocal, engine
import src.shopora.db.models  # noqa: F401
from src.shopora.modules.setup.service import is_setup_completed
from src.shopora.modules.setup.wizard_view import SetupWizardWindow


class PlaceholderMainWindow(QWidget):
    """Temporary landing window after initial setup completes."""

    def __init__(self, store_name: str, admin_username: str) -> None:
        super().__init__()
        self.setWindowTitle("Shopora — داشبورد اصلی")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(520, 300)

        layout = QVBoxLayout(self)
        label = QLabel(
            f"خوش آمدید!\n\nفروشگاه فعال: {store_name}\nحساب مدیر اصلی: {admin_username}\n\n"
            "راه‌اندازی اولیه با موفقیت انجام شده است."
        )
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)


def main() -> None:
    Base.metadata.create_all(bind=engine)
    app = QApplication(sys.argv)

    db = SessionLocal()
    try:
        already_configured = is_setup_completed(db)
    finally:
        db.close()

    holder: dict[str, QWidget] = {}

    def open_main_window(store=None, admin_user=None) -> None:
        store_title = store.name if store else "فروشگاه ثبت‌شده"
        user_title = admin_user.username if admin_user else "admin"
        win = PlaceholderMainWindow(store_title, user_title)
        holder["main_window"] = win
        win.show()

    if not already_configured:
        wizard = SetupWizardWindow(on_completed=open_main_window)
        holder["wizard"] = wizard
        wizard.show()
    else:
        open_main_window()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()