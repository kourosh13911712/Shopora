from sqlalchemy.orm import Session

from src.shopora.db.models import ActivityLog, Store, User


def get_primary_store(db: Session) -> Store | None:
    """Return the primary store record if configured."""
    return db.query(Store).order_by(Store.id.asc()).first()


def update_store_info(
    db: Session,
    *,
    actor: User,
    name: str,
    address: str,
    branch_count: int,
    website_or_email: str | None,
    phone: str,
    extra_info: str | None,
    currency: str,
) -> Store:
    """Update primary store details and log the change (main_admin only)."""
    if actor.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی اجازه ویرایش اطلاعات فروشگاه را دارد.")

    if branch_count < 1:
        raise ValueError("تعداد شعب باید حداقل ۱ باشد.")

    if not name.strip() or not address.strip() or not phone.strip():
        raise ValueError("نام فروشگاه، آدرس و تلفن ثابت الزامی هستند.")

    if currency not in {"TOMAN", "IRR"}:
        raise ValueError("واحد پول انتخاب‌شده نامعتبر است.")

    store = get_primary_store(db)
    if store is None:
        raise ValueError("اطلاعات فروشگاه در سیستم یافت نشد.")

    store.name = name.strip()
    store.address = address.strip()
    store.branch_count = branch_count
    store.website_or_email = (
        website_or_email.strip() if website_or_email and website_or_email.strip() else None
    )
    store.phone = phone.strip()
    store.extra_info = extra_info.strip() if extra_info and extra_info.strip() else None
    store.currency = currency

    db.flush()
    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="STORE_INFO_UPDATED",
            entity_type="store",
            entity_id=str(store.id),
            details=f"Updated store '{store.name}' (branches={store.branch_count}, currency={store.currency}).",
        )
    )
    db.commit()
    db.refresh(store)
    return store


def list_activity_logs(db: Session, limit: int = 100) -> list[tuple[ActivityLog, str]]:
    """Return recent activity logs paired with actor username or 'سیستم'."""
    rows = (
        db.query(ActivityLog, User.username)
        .outerjoin(User, ActivityLog.actor_id == User.id)
        .order_by(ActivityLog.id.desc())
        .limit(limit)
        .all()
    )
    return [(log, username or "سیستم") for log, username in rows]