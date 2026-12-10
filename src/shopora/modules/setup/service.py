from sqlalchemy.orm import Session

from src.shopora.db.models import ActivityLog, Store, User, hash_password


def is_setup_completed(db: Session) -> bool:
    """Return True if a store and a main administrator already exist."""
    has_store = db.query(Store.id).first() is not None
    has_admin = db.query(User.id).filter(User.role == "main_admin").first() is not None
    return has_store and has_admin


def complete_initial_setup(
    db: Session,
    *,
    admin_first_name: str,
    admin_last_name: str,
    admin_mobile: str,
    admin_username: str,
    admin_password: str,
    store_name: str,
    store_address: str,
    branch_count: int = 1,
    website_or_email: str | None = None,
    store_phone: str,
    extra_info: str | None = None,
    currency: str = "TOMAN",
) -> tuple[Store, User]:
    """Create the initial store and main administrator account in a single transaction."""
    if is_setup_completed(db):
        raise ValueError("Initial setup has already been completed.")

    if branch_count < 1:
        raise ValueError("Branch count must be at least 1.")

    full_name = f"{admin_first_name.strip()} {admin_last_name.strip()}".strip()
    if not full_name or not admin_mobile.strip() or not admin_username.strip() or not admin_password:
        raise ValueError("Required administrator fields are missing.")

    if not store_name.strip() or not store_address.strip() or not store_phone.strip():
        raise ValueError("Required store fields are missing.")

    store = Store(
        name=store_name.strip(),
        address=store_address.strip(),
        branch_count=branch_count,
        website_or_email=website_or_email.strip() if website_or_email and website_or_email.strip() else None,
        phone=store_phone.strip(),
        extra_info=extra_info.strip() if extra_info and extra_info.strip() else None,
        currency=currency,
    )
    db.add(store)
    db.flush()

    admin_user = User(
        username=admin_username.strip(),
        full_name=full_name,
        phone=admin_mobile.strip(),
        role="main_admin",
        department="مدیریت کل",
        job_title="مدیر اصلی",
        password_hash=hash_password(admin_password),
        must_change_password=False,
        is_active=True,
    )
    db.add(admin_user)
    db.flush()

    log = ActivityLog(
        actor_id=admin_user.id,
        action="INITIAL_SETUP_COMPLETED",
        entity_type="store",
        entity_id=str(store.id),
        details=f"Store '{store.name}' and main admin '{admin_user.username}' created.",
    )
    db.add(log)
    db.commit()
    db.refresh(store)
    db.refresh(admin_user)
    return store, admin_user