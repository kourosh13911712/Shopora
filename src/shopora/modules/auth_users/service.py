from datetime import datetime, timezone
import re
import secrets
from sqlalchemy.orm import Session

from src.shopora.db.models import (
    ActivityLog,
    HiringRequest,
    PasswordResetRequest,
    User,
    hash_password,
    verify_password,
)


def _slugify_username(full_name: str, existing_usernames: set[str]) -> str:
    base = re.sub(r"[^a-zA-Z0-9_]+", ".", full_name.strip().lower()).strip(".")
    if not base:
        base = "user"
    candidate = base
    counter = 1
    while candidate in existing_usernames:
        counter += 1
        candidate = f"{base}{counter}"
    return candidate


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


def create_user_direct(
    db: Session,
    *,
    actor: User,
    username: str,
    full_name: str,
    phone: str | None,
    role: str,
    department: str | None,
    job_title: str | None,
    password: str,
) -> User:
    """Allow main_admin to directly create a user or department_manager."""
    if actor.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی اجازه ایجاد مستقیم کاربر را دارد.")

    if role not in {"main_admin", "department_manager", "staff"}:
        raise ValueError("نقش کاربری نامعتبر است.")

    clean_username = username.strip()
    if not clean_username or not full_name.strip() or len(password) < 6:
        raise ValueError("نام کاربری، نام کامل و رمز عبور (حداقل ۶ کاراکتر) الزامی هستند.")

    if db.query(User.id).filter(User.username == clean_username).first() is not None:
        raise ValueError("این نام کاربری قبلاً ثبت شده است.")

    new_user = User(
        username=clean_username,
        full_name=full_name.strip(),
        phone=phone.strip() if phone and phone.strip() else None,
        role=role,
        department=department.strip() if department and department.strip() else None,
        job_title=job_title.strip() if job_title and job_title.strip() else None,
        password_hash=hash_password(password),
        must_change_password=False,
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="USER_CREATED_DIRECT",
            entity_type="user",
            entity_id=str(new_user.id),
            details=f"Created user '{new_user.username}' with role '{new_user.role}'.",
        )
    )
    db.commit()
    db.refresh(new_user)
    return new_user


def submit_hiring_request(
    db: Session,
    *,
    requester: User,
    applicant_name: str,
    phone: str,
    home_address: str,
    work_history: str | None,
    hiring_details: str | None,
    department: str,
    job_title: str,
) -> HiringRequest:
    """Submit a hiring request from a department manager (or main admin)."""
    if requester.role not in {"department_manager", "main_admin"}:
        raise PermissionError("شما مجوز ثبت درخواست استخدام ندارید.")

    if not applicant_name.strip() or not phone.strip() or not home_address.strip():
        raise ValueError("نام متقاضی، شماره تماس و نشانی منزل الزامی هستند.")
    if not department.strip() or not job_title.strip():
        raise ValueError("بخش و عنوان شغلی الزامی هستند.")

    req = HiringRequest(
        requester_id=requester.id,
        applicant_name=applicant_name.strip(),
        phone=phone.strip(),
        home_address=home_address.strip(),
        work_history=work_history.strip() if work_history and work_history.strip() else None,
        hiring_details=hiring_details.strip() if hiring_details and hiring_details.strip() else None,
        department=department.strip(),
        job_title=job_title.strip(),
        status="PENDING",
        rejection_reason=None,
    )
    db.add(req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=requester.id,
            action="HIRING_REQUEST_SUBMITTED",
            entity_type="hiring_request",
            entity_id=str(req.id),
            details=f"Hiring request for '{req.applicant_name}' ({req.department} - {req.job_title}).",
        )
    )
    db.commit()
    db.refresh(req)
    return req


def review_hiring_request(
    db: Session,
    *,
    reviewer: User,
    request_id: int,
    approve: bool,
    rejection_reason: str | None = None,
    initial_password: str | None = None,
) -> tuple[HiringRequest, User | None]:
    """Approve (and create user account) or reject (with mandatory reason) a hiring request."""
    if reviewer.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست‌های استخدام را بررسی کند.")

    req = db.query(HiringRequest).filter(HiringRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست استخدام یافت نشد.")

    if req.status != "PENDING":
        raise ValueError("فقط درخواست‌های در انتظار بررسی قابل تصمیم‌گیری هستند.")

    created_user: User | None = None
    if approve:
        existing = {u[0] for u in db.query(User.username).all()}
        username = _slugify_username(req.applicant_name, existing)
        temp_password = initial_password if initial_password else secrets.token_urlsafe(8)
        created_user = User(
            username=username,
            full_name=req.applicant_name,
            phone=req.phone,
            role="staff",
            department=req.department,
            job_title=req.job_title,
            password_hash=hash_password(temp_password),
            must_change_password=True,
            is_active=True,
        )
        db.add(created_user)
        db.flush()
        req.status = "APPROVED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = None

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="HIRING_REQUEST_APPROVED",
                entity_type="hiring_request",
                entity_id=str(req.id),
                details=f"Approved hiring request #{req.id}; created staff user '{created_user.username}'.",
            )
        )
    else:
        if not rejection_reason or not rejection_reason.strip():
            raise ValueError("برای رد درخواست استخدام، ثبت دلیل رد اجباری است.")
        req.status = "REJECTED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = rejection_reason.strip()

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="HIRING_REQUEST_REJECTED",
                entity_type="hiring_request",
                entity_id=str(req.id),
                details=f"Rejected hiring request #{req.id}: {req.rejection_reason}",
            )
        )

    db.commit()
    db.refresh(req)
    if created_user is not None:
        db.refresh(created_user)
    return req, created_user


def resolve_password_reset(
    db: Session,
    *,
    actor: User,
    target_username: str,
    reason: str,
    mode: str,
    new_password: str | None = None,
) -> tuple[PasswordResetRequest, str | None]:
    """Resolve a password reset with either a one-time temp password or an explicit new password."""
    if actor.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست بازیابی رمز عبور را انجام دهد.")

    if not reason or not reason.strip():
        raise ValueError("ثبت دلیل درخواست بازیابی رمز عبور الزامی است.")

    target_user = db.query(User).filter(User.username == target_username.strip()).first()
    if target_user is None:
        raise ValueError("کاربر مورد نظر یافت نشد.")

    generated_temp: str | None = None
    if mode == "TEMP_ONE_TIME":
        generated_temp = secrets.token_urlsafe(8)
        target_user.password_hash = hash_password(generated_temp)
        target_user.must_change_password = True
    elif mode == "SET_NEW_PASSWORD":
        if not new_password or len(new_password) < 6:
            raise ValueError("رمز عبور جدید باید حداقل ۶ کاراکتر باشد.")
        target_user.password_hash = hash_password(new_password)
        target_user.must_change_password = False
    else:
        raise ValueError("حالت بازیابی رمز عبور نامعتبر است.")

    reset_req = PasswordResetRequest(
        target_user_id=target_user.id,
        requester_id=actor.id,
        resolved_by_id=actor.id,
        reason=reason.strip(),
        reset_mode=mode,
        status="COMPLETED",
        resolved_at=datetime.now(timezone.utc),
    )
    db.add(reset_req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="PASSWORD_RESET_COMPLETED",
            entity_type="password_reset_request",
            entity_id=str(reset_req.id),
            details=f"Password reset ({mode}) completed for user '{target_user.username}'.",
        )
    )
    db.commit()
    db.refresh(reset_req)
    return reset_req, generated_temp