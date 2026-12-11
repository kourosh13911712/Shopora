from collections.abc import Generator
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from src.shopora.db.models import User
from src.shopora.db.session import SessionLocal


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_actor(
    x_user_id: int | None = Header(default=None, alias="X-User-Id"),
    db: Session = Depends(get_db),
) -> User:
    if x_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="هدر X-User-Id الزامی است.",
        )
    user = db.query(User).filter(User.id == x_user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="کاربر یافت نشد یا حساب کاربری غیرفعال است.",
        )
    return user