from sqlalchemy.orm import Session

from src.shopora.db.models import ActivityLog, User, verify_password


def authenticate_user(db: Session, username: str, password: str) -> User:
    """Authenticate a user by username and password and record an activity log."""
    clean_username = username.strip()
    if not clean_username or not password:
        raise ValueError("نام کاربری و رمز عبور الزامی هستند.")

    user = db.query(User).filter(User.username == clean_username).first()
    if user is None or not verify_password(password, user.password_hash):
        raise ValueError("نام کاربری یا رمز عبور نادرست است.")

    if not user.is_active:
        raise ValueError("این حساب کاربری غیرفعال است. با مدیر سیستم تماس بگیرید.")

    log = ActivityLog(
        actor_id=user.id,
        action="USER_LOGIN",
        entity_type="user",
        entity_id=str(user.id),
        details=f"User '{user.username}' logged in with role '{user.role}'.",
    )
    db.add(log)
    db.commit()
    db.refresh(user)
    return user