from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.shopora.db.session import SessionLocal
from src.shopora.modules.auth_users.service import authenticate_user


class LoginWindow(QWidget):
    """RTL login screen for Shopora."""

    def __init__(self, on_login_success=None) -> None:
        super().__init__()
        self.on_login_success = on_login_success
        self.setWindowTitle("ورود به Shopora — نسخه ۱.۰.۰")
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setMinimumSize(440, 300)

        self.setFont(QFont("Tahoma", 10))
        self._apply_styles()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(14)

        title = QLabel("ورود به حساب کاربری Shopora")
        title.setObjectName("TitleLabel")
        layout.addWidget(title)

        subtitle = QLabel("نام کاربری و رمز عبور خود را وارد کنید.")
        subtitle.setObjectName("SubtitleLabel")
        layout.addWidget(subtitle)

        form = QFormLayout()
        form.setSpacing(12)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("نام کاربری")

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setPlaceholderText("رمز عبور")
        self.password_input.returnPressed.connect(self._handle_login)

        form.addRow("نام کاربری:", self.username_input)
        form.addRow("رمز عبور:", self.password_input)
        layout.addLayout(form)

        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.login_btn = QPushButton("ورود")
        self.login_btn.setObjectName("PrimaryButton")
        self.login_btn.clicked.connect(self._handle_login)
        btn_row.addWidget(self.login_btn)

        layout.addLayout(btn_row)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                background-color: #f7f9fc;
                color: #1e293b;
            }
            QLabel#TitleLabel {
                font-size: 16px;
                font-weight: bold;
                color: #0f172a;
            }
            QLabel#SubtitleLabel {
                color: #475569;
            }
            QLineEdit {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 7px 10px;
            }
            QLineEdit:focus {
                border: 1px solid #2563eb;
            }
            QPushButton#PrimaryButton {
                background-color: #2563eb;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 9px 24px;
                font-weight: bold;
            }
            QPushButton#PrimaryButton:hover {
                background-color: #1d4ed8;
            }
            """
        )

    def _handle_login(self) -> None:
        db = SessionLocal()
        try:
            user = authenticate_user(
                db,
                self.username_input.text(),
                self.password_input.text(),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "خطای ورود", str(exc))
            return
        except Exception as exc:
            db.rollback()
            QMessageBox.critical(self, "خطای سیستم", f"امکان ورود وجود ندارد:\n{exc}")
            return
        finally:
            db.close()

        if callable(self.on_login_success):
            self.on_login_success(user)
        self.close()