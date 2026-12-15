from datetime import datetime, timezone
import re
import secrets
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.shopora.db.models import (
    ActivityLog,
    DeletionRequest,
    HiringRequest,
    PasswordResetRequest,
    ReactivationRequest,
    ResignationRequest,
    User,
    hash_password,
    verify_password,
)


def _build_unique_username(
    db: Session,
    first_name: str,
    last_name: str,
    fallback_prefix: str = "staff",
) -> str:
    raw = f"{first_name.strip()}.{last_name.strip()}".lower()
    latin_part = re.sub(r"[^a-z0-9_]+", ".", raw).strip(".")
    base = latin_part if latin_part else fallback_prefix

    existing = {u[0] for u in db.query(User.username).all()}
    if base not in existing:
        return base

    counter = 1
    while f"{base}_{counter}" in existing:
        counter += 1
    return f"{base}_{counter}"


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


def activate_user_direct(
    db: Session,
    *,
    actor: User,
    target_user_id: int,
) -> User:
    """Allow main_admin to directly reactivate an inactive user account."""
    if actor.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند مستقیم حساب کاربر را فعال کند.")

    target = db.query(User).filter(User.id == target_user_id).first()
    if target is None:
        raise ValueError("کاربر مورد نظر یافت نشد.")

    if target.is_active:
        raise ValueError(f"حساب کاربری «{target.username}» هم‌اکنون فعال است.")

    target.is_active = True
    db.flush()

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="USER_REACTIVATED_DIRECT",
            entity_type="user",
            entity_id=str(target.id),
            details=f"Main admin reactivated user '{target.username}' (id={target.id}).",
        )
    )
    db.commit()
    db.refresh(target)
    return target


def submit_reactivation_request(
    db: Session,
    *,
    requester: User,
    target_username: str,
    reason: str,
) -> ReactivationRequest:
    """Allow department_manager to submit a reactivation request for an inactive user."""
    if requester.role != "department_manager":
        raise PermissionError("فقط مدیر بخش مجاز به ثبت درخواست فعال‌سازی مجدد است.")

    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValueError("ثبت دلیل درخواست فعال‌سازی مجدد الزامی است.")

    target = db.query(User).filter(User.username == target_username.strip()).first()
    if target is None:
        raise ValueError("کاربر هدف یافت نشد.")

    if target.is_active:
        raise ValueError(f"حساب «{target.username}» در حال حاضر فعال است.")

    req = ReactivationRequest(
        target_user_id=target.id,
        target_username_snapshot=target.username,
        target_fullname_snapshot=target.full_name,
        requester_id=requester.id,
        reason=clean_reason,
        status="PENDING",
        rejection_reason=None,
    )
    db.add(req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=requester.id,
            action="REACTIVATION_REQUEST_SUBMITTED",
            entity_type="reactivation_request",
            entity_id=str(req.id),
            details=f"Reactivation request submitted for user '{target.username}': {clean_reason}",
        )
    )
    db.commit()
    db.refresh(req)
    return req


def review_reactivation_request(
    db: Session,
    *,
    reviewer: User,
    request_id: int,
    approve: bool,
    rejection_reason: str | None = None,
) -> ReactivationRequest:
    """Allow only main_admin to approve (activating user) or reject (with mandatory reason) reactivation."""
    if reviewer.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست‌های فعال‌سازی را بررسی کند.")

    req = db.query(ReactivationRequest).filter(ReactivationRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست فعال‌سازی یافت نشد.")

    if req.status != "PENDING":
        raise ValueError("فقط درخواست‌های در انتظار بررسی قابل تصمیم‌گیری هستند.")

    if approve:
        target = db.query(User).filter(User.id == req.target_user_id).first()
        if target is None:
            raise ValueError("کاربر هدف دیگر در سیستم وجود ندارد.")
        target.is_active = True
        req.status = "APPROVED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = None
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="REACTIVATION_REQUEST_APPROVED",
                entity_type="reactivation_request",
                entity_id=str(req.id),
                details=f"Approved reactivation request #{req.id}; user '{target.username}' is active.",
            )
        )
    else:
        clean_rejection = rejection_reason.strip() if rejection_reason else ""
        if not clean_rejection:
            raise ValueError("برای رد درخواست فعال‌سازی، ثبت دلیل رد اجباری است.")
        req.status = "REJECTED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = clean_rejection
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="REACTIVATION_REQUEST_REJECTED",
                entity_type="reactivation_request",
                entity_id=str(req.id),
                details=f"Rejected reactivation request #{req.id}: {clean_rejection}",
            )
        )

    db.commit()
    db.refresh(req)
    return req


def _perform_hard_delete_user(db: Session, *, actor: User, target: User) -> str:
    if target.role == "main_admin" or target.id == actor.id:
        raise ValueError("حساب مدیر اصلی قابل حذف نیست.")

    deleted_username = target.username
    target_id = target.id

    try:
        db.query(ResignationRequest).filter(
            ResignationRequest.requester_id == target.id
        ).delete(synchronize_session=False)
        db.query(ResignationRequest).filter(
            ResignationRequest.reviewer_id == target.id
        ).update({ResignationRequest.reviewer_id: None}, synchronize_session=False)

        db.query(ReactivationRequest).filter(
            ReactivationRequest.target_user_id == target.id
        ).delete(synchronize_session=False)
        db.query(ReactivationRequest).filter(
            ReactivationRequest.requester_id == target.id
        ).delete(synchronize_session=False)
        db.query(ReactivationRequest).filter(
            ReactivationRequest.reviewer_id == target.id
        ).update({ReactivationRequest.reviewer_id: None}, synchronize_session=False)

        db.query(DeletionRequest).filter(
            DeletionRequest.target_user_id == target.id
        ).delete(synchronize_session=False)
        db.query(DeletionRequest).filter(
            DeletionRequest.reviewer_id == target.id
        ).update({DeletionRequest.reviewer_id: None}, synchronize_session=False)

        db.query(ActivityLog).filter(ActivityLog.actor_id == target.id).update(
            {ActivityLog.actor_id: None}, synchronize_session=False
        )

        db.delete(target)
        db.flush()

        db.add(
            ActivityLog(
                actor_id=actor.id,
                action="USER_DELETED",
                entity_type="user",
                entity_id=str(target_id),
                details=f"Deleted user '{deleted_username}' (id={target_id}).",
            )
        )
        return deleted_username
    except SQLAlchemyError as exc:
        raise ValueError(
            f"امکان حذف کامل کاربر «{deleted_username}» به دلیل وابستگی دیتابیس وجود ندارد:\n{exc}"
        ) from exc


def delete_user_account(
    db: Session,
    *,
    actor: User,
    target_user_id: int,
) -> str:
    """Allow only main_admin to directly delete a non-main_admin user account."""
    if actor.role != "main_admin":
        raise PermissionError(
            "فقط مدیر اصلی می‌تواند مستقیم کاربر را حذف کند. مدیر بخش باید درخواست حذف ثبت کند."
        )

    target = db.query(User).filter(User.id == target_user_id).first()
    if target is None:
        raise ValueError("کاربر مورد نظر یافت نشد.")

    deleted_username = _perform_hard_delete_user(db, actor=actor, target=target)
    db.commit()
    return deleted_username


def submit_deletion_request(
    db: Session,
    *,
    requester: User,
    target_username: str,
    reason: str,
) -> DeletionRequest:
    """Allow department_manager to submit a deletion request for a user."""
    if requester.role != "department_manager":
        raise PermissionError("فقط مدیر بخش مجاز به ثبت درخواست حذف/اخراج است.")

    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValueError("ثبت دلیل درخواست حذف/اخراج الزامی است.")

    target = db.query(User).filter(User.username == target_username.strip()).first()
    if target is None:
        raise ValueError("کاربر هدف یافت نشد.")

    if target.role == "main_admin":
        raise ValueError("امکان ثبت درخواست حذف برای مدیر اصلی وجود ندارد.")

    req = DeletionRequest(
        target_user_id=target.id,
        target_username_snapshot=target.username,
        target_fullname_snapshot=target.full_name,
        requester_id=requester.id,
        reason=clean_reason,
        status="PENDING",
        rejection_reason=None,
    )
    db.add(req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=requester.id,
            action="DELETION_REQUEST_SUBMITTED",
            entity_type="deletion_request",
            entity_id=str(req.id),
            details=f"Deletion request submitted for user '{target.username}': {clean_reason}",
        )
    )
    db.commit()
    db.refresh(req)
    return req


def review_deletion_request(
    db: Session,
    *,
    reviewer: User,
    request_id: int,
    approve: bool,
    rejection_reason: str | None = None,
) -> DeletionRequest:
    """Allow only main_admin to approve (deleting user) or reject (with mandatory reason) a deletion request."""
    if reviewer.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست‌های حذف را بررسی کند.")

    req = db.query(DeletionRequest).filter(DeletionRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست حذف یافت نشد.")

    if req.status != "PENDING":
        raise ValueError("فقط درخواست‌های در انتظار بررسی قابل تصمیم‌گیری هستند.")

    if approve:
        target = db.query(User).filter(User.id == req.target_user_id).first()
        if target is None:
            raise ValueError("کاربر هدف دیگر در سیستم وجود ندارد.")
        _perform_hard_delete_user(db, actor=reviewer, target=target)
        req.status = "APPROVED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = None
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="DELETION_REQUEST_APPROVED",
                entity_type="deletion_request",
                entity_id=str(req.id),
                details=f"Approved deletion request #{req.id}; user '{req.target_username_snapshot}' deleted.",
            )
        )
    else:
        clean_rejection = rejection_reason.strip() if rejection_reason else ""
        if not clean_rejection:
            raise ValueError("برای رد درخواست حذف، ثبت دلیل رد اجباری است.")
        req.status = "REJECTED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = clean_rejection
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="DELETION_REQUEST_REJECTED",
                entity_type="deletion_request",
                entity_id=str(req.id),
                details=f"Rejected deletion request #{req.id}: {clean_rejection}",
            )
        )

    db.commit()
    db.refresh(req)
    return req


def submit_resignation_request(
    db: Session,
    *,
    requester: User,
    reason: str,
) -> ResignationRequest:
    """Allow staff to submit a resignation request to main_admin."""
    if requester.role != "staff":
        raise PermissionError("فقط کارمند مجاز به ارسال فرم استعفا است.")

    clean_reason = reason.strip() if reason else ""
    if not clean_reason:
        raise ValueError("ثبت دلیل استعفا الزامی است.")

    req = ResignationRequest(
        requester_id=requester.id,
        reason=clean_reason,
        status="PENDING",
        rejection_reason=None,
    )
    db.add(req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=requester.id,
            action="RESIGNATION_REQUEST_SUBMITTED",
            entity_type="resignation_request",
            entity_id=str(req.id),
            details=f"Staff '{requester.username}' submitted resignation request #{req.id}.",
        )
    )
    db.commit()
    db.refresh(req)
    return req


def review_resignation_request(
    db: Session,
    *,
    reviewer: User,
    request_id: int,
    approve: bool,
    rejection_reason: str | None = None,
) -> ResignationRequest:
    """Allow only main_admin to approve or reject (with mandatory reason) a staff resignation request."""
    if reviewer.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست‌های استعفا را بررسی کند.")

    req = db.query(ResignationRequest).filter(ResignationRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست استعفا یافت نشد.")

    if req.status != "PENDING":
        raise ValueError("فقط درخواست‌های در انتظار بررسی قابل تصمیم‌گیری هستند.")

    if approve:
        staff_user = db.query(User).filter(User.id == req.requester_id).first()
        if staff_user is not None:
            staff_user.is_active = False
        req.status = "APPROVED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = None
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="RESIGNATION_REQUEST_APPROVED",
                entity_type="resignation_request",
                entity_id=str(req.id),
                details=f"Approved resignation request #{req.id} for user_id={req.requester_id}.",
            )
        )
    else:
        clean_rejection = rejection_reason.strip() if rejection_reason else ""
        if not clean_rejection:
            raise ValueError("برای رد درخواست استعفا، ثبت دلیل رد اجباری است.")
        req.status = "REJECTED"
        req.reviewer_id = reviewer.id
        req.rejection_reason = clean_rejection
        req.reviewed_at = datetime.now(timezone.utc)

        db.add(
            ActivityLog(
                actor_id=reviewer.id,
                action="RESIGNATION_REQUEST_REJECTED",
                entity_type="resignation_request",
                entity_id=str(req.id),
                details=f"Rejected resignation request #{req.id}: {clean_rejection}",
            )
        )

    db.commit()
    db.refresh(req)
    return req


def submit_hiring_request(
    db: Session,
    *,
    requester: User,
    first_name: str,
    last_name: str,
    phone: str,
    home_address: str,
    work_history: str | None,
    hiring_details: str | None,
    department: str,
    job_title: str,
) -> HiringRequest:
    """Submit a hiring request from a department manager."""
    if requester.role != "department_manager":
        raise PermissionError("فقط مدیر بخش مجاز به ثبت درخواست استخدام است.")

    clean_first = first_name.strip() if first_name else ""
    clean_last = last_name.strip() if last_name else ""
    applicant_full_name = f"{clean_first} {clean_last}".strip()

    if not clean_first or not clean_last or not phone.strip() or not home_address.strip():
        raise ValueError("نام، نام خانوادگی، شماره تماس و نشانی منزل متقاضی الزامی هستند.")
    if not department.strip() or not job_title.strip():
        raise ValueError("بخش و عنوان شغلی الزامی هستند.")

    req = HiringRequest(
        requester_id=requester.id,
        applicant_name=applicant_full_name,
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
        name_parts = req.applicant_name.strip().split(" ", 1)
        first_part = name_parts[0]
        last_part = name_parts[1] if len(name_parts) > 1 else ""
        username = _build_unique_username(db, first_part, last_part, fallback_prefix="staff")
        temp_password = initial_password if initial_password else secrets.token_urlsafe(8)
        created_user = User(
            username=username,
            full_name=req.applicant_name.strip(),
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

def submit_password_reset_request(
    db: Session,
    *,
    requester: User,
    target_username: str,
    reason: str,
    requested_mode: str = "TEMP_ONE_TIME",
    manager_note: str | None = None,
) -> PasswordResetRequest:
    """Submit a password reset request.
    - Staff submissions start as PENDING for department manager review/forwarding.
    - Department manager submissions are forwarded directly to main_admin (FORWARDED_TO_ADMIN).
    """
    clean_username = (target_username or "").strip() or requester.username
    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValueError("ثبت دلیل درخواست بازیابی رمز عبور الزامی است.")

    mode = (requested_mode or "TEMP_ONE_TIME").strip().upper()
    if mode not in {"TEMP_ONE_TIME", "SET_NEW_PASSWORD"}:
        raise ValueError("نوع بازیابی درخواستی نامعتبر است.")

    target_user = db.query(User).filter(User.username == clean_username).first()
    if target_user is None:
        raise ValueError("کاربر مورد نظر یافت نشد.")

    now = datetime.now(timezone.utc)
    if requester.role == "department_manager":
        status = "FORWARDED_TO_ADMIN"
        mgr_id = requester.id
        mgr_note = (manager_note or "ارسال مستقیم توسط مدیر بخش").strip()
        fwd_at = now
    else:
        status = "PENDING"
        mgr_id = None
        mgr_note = None
        fwd_at = None

    req = PasswordResetRequest(
        target_user_id=target_user.id,
        requester_id=requester.id,
        reason=clean_reason,
        reset_mode=mode,
        status=status,
        manager_reviewed_by_id=mgr_id,
        manager_note=mgr_note,
        manager_forwarded_at=fwd_at,
    )
    db.add(req)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=requester.id,
            action="PASSWORD_RESET_REQUEST_SUBMITTED",
            entity_type="password_reset_request",
            entity_id=str(req.id),
            details=(
                f"User '{requester.username}' submitted password reset request #{req.id} "
                f"for '{target_user.username}' with status '{status}'."
            ),
        )
    )
    db.commit()
    db.refresh(req)
    return req


def forward_password_reset_request(
    db: Session,
    *,
    manager: User,
    request_id: int,
    approve: bool,
    note_or_reason: str,
) -> PasswordResetRequest:
    """Department manager reviews a pending password reset request and forwards it to main_admin or rejects it."""
    if manager.role not in {"department_manager", "main_admin"}:
        raise PermissionError("فقط مدیر بخش یا مدیر اصلی مجاز به بررسی و ارسال درخواست به مدیر اصلی است.")

    req = db.query(PasswordResetRequest).filter(PasswordResetRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست بازیابی رمز عبور یافت نشد.")
    if req.status != "PENDING":
        raise ValueError("تنها درخواست‌های در وضعیت «در انتظار بررسی» قابل اقدام هستند.")

    clean_text = (note_or_reason or "").strip()
    if not clean_text:
        raise ValueError("ثبت توضیح مدیر بخش یا دلیل رد الزامی است.")

    now = datetime.now(timezone.utc)
    req.manager_reviewed_by_id = manager.id
    req.manager_forwarded_at = now

    if approve:
        req.status = "FORWARDED_TO_ADMIN"
        req.manager_note = clean_text
        action = "PASSWORD_RESET_FORWARDED_TO_ADMIN"
        details = f"Manager '{manager.username}' forwarded password reset request #{req.id} to main_admin."
    else:
        req.status = "REJECTED"
        req.rejection_reason = clean_text
        action = "PASSWORD_RESET_REJECTED_BY_MANAGER"
        details = f"Manager '{manager.username}' rejected password reset request #{req.id}: {clean_text}"

    db.add(
        ActivityLog(
            actor_id=manager.id,
            action=action,
            entity_type="password_reset_request",
            entity_id=str(req.id),
            details=details,
        )
    )
    db.commit()
    db.refresh(req)
    return req


def review_password_reset_request(
    db: Session,
    *,
    admin: User,
    request_id: int,
    approve: bool,
    mode: str | None = None,
    new_password: str | None = None,
    rejection_reason: str | None = None,
) -> tuple[PasswordResetRequest, str | None]:
    """Main admin approves and executes a password reset request or rejects it with a reason."""
    if admin.role != "main_admin":
        raise PermissionError("فقط مدیر اصلی می‌تواند درخواست بازیابی رمز عبور را تأیید یا رد نهایی کند.")

    req = db.query(PasswordResetRequest).filter(PasswordResetRequest.id == request_id).first()
    if req is None:
        raise ValueError("درخواست بازیابی رمز عبور یافت نشد.")
    if req.status not in {"PENDING", "FORWARDED_TO_ADMIN"}:
        raise ValueError("این درخواست قبلاً تعیین تکلیف شده است.")

    now = datetime.now(timezone.utc)
    if not approve:
        clean_reason = (rejection_reason or "").strip()
        if not clean_reason:
            raise ValueError("ثبت دلیل رد درخواست توسط مدیر اصلی الزامی است.")
        req.status = "REJECTED"
        req.resolved_by_id = admin.id
        req.rejection_reason = clean_reason
        req.resolved_at = now

        db.add(
            ActivityLog(
                actor_id=admin.id,
                action="PASSWORD_RESET_REJECTED_BY_ADMIN",
                entity_type="password_reset_request",
                entity_id=str(req.id),
                details=f"Main admin '{admin.username}' rejected password reset request #{req.id}: {clean_reason}",
            )
        )
        db.commit()
        db.refresh(req)
        return req, None

    target_user = db.query(User).filter(User.id == req.target_user_id).first()
    if target_user is None:
        raise ValueError("کاربر هدف یافت نشد.")

    effective_mode = (mode or req.reset_mode or "TEMP_ONE_TIME").strip().upper()
    generated_temp: str | None = None

    if effective_mode == "TEMP_ONE_TIME":
        generated_temp = secrets.token_urlsafe(8)
        target_user.password_hash = hash_password(generated_temp)
        target_user.must_change_password = True
    elif effective_mode == "SET_NEW_PASSWORD":
        if not new_password or len(new_password.strip()) < 6:
            raise ValueError("رمز عبور جدید باید حداقل ۶ کاراکتر باشد.")
        target_user.password_hash = hash_password(new_password.strip())
        target_user.must_change_password = False
    else:
        raise ValueError("حالت بازیابی رمز عبور نامعتبر است.")

    req.reset_mode = effective_mode
    req.status = "COMPLETED"
    req.resolved_by_id = admin.id
    req.resolved_at = now

    db.add(
        ActivityLog(
            actor_id=admin.id,
            action="PASSWORD_RESET_COMPLETED",
            entity_type="password_reset_request",
            entity_id=str(req.id),
            details=(
                f"Main admin '{admin.username}' completed password reset request #{req.id} "
                f"({effective_mode}) for user '{target_user.username}'."
            ),
        )
    )
    db.commit()
    db.refresh(req)
    return req, generated_temp


def change_user_password(
    db: Session,
    *,
    user_id: int,
    current_password: str,
    new_password: str,
) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise ValueError("کاربر یافت نشد.")
    if not verify_password(current_password or "", user.password_hash):
        raise ValueError("رمز عبور فعلی یا رمز موقت اشتباه است.")
    clean_new = (new_password or "").strip()
    if len(clean_new) < 6:
        raise ValueError("رمز عبور جدید باید حداقل ۶ کاراکتر باشد.")
    user.password_hash = hash_password(clean_new)
    if hasattr(user, "must_change_password"):
        user.must_change_password = False
    db.add(
        ActivityLog(
            actor_id=user.id,
            action="PASSWORD_CHANGED",
            entity_type="user",
            entity_id=str(user.id),
            details=f"User '{user.username}' changed their password.",
        )
    )
    db.commit()
    db.refresh(user)
    return user
