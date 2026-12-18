from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.shopora.db.models import ActivityLog, Product, StockMovement, User


def _normalize_barcode(barcode: str | None) -> str | None:
    if barcode is None:
        return None
    cleaned = barcode.strip()
    return cleaned if cleaned else None


def find_product_by_barcode_or_sku(
    db: Session,
    code: str,
    *,
    only_active: bool = False,
) -> Product | None:
    """Find a product by exact barcode match first, then by exact SKU match."""
    cleaned = (code or "").strip()
    if not cleaned:
        return None

    query = db.query(Product)
    if only_active:
        query = query.filter(Product.is_active.is_(True))

    product = query.filter(Product.barcode == cleaned).first()
    if product is not None:
        return product

    return query.filter(Product.sku == cleaned).first()


def create_product(
    db: Session,
    *,
    actor: User,
    sku: str,
    barcode: str | None = None,
    name: str,
    category: str | None,
    unit: str | None,
    cost_price: float,
    sale_price: float,
    initial_stock: int,
    min_stock: int,
) -> Product:
    """Create a new product and record initial stock movement if initial_stock > 0."""
    clean_sku = sku.strip()
    clean_barcode = _normalize_barcode(barcode)
    clean_name = name.strip()
    if not clean_sku or not clean_name:
        raise ValueError("کد/بارکد کالا و نام کالا الزامی هستند.")

    if cost_price < 0 or sale_price < 0:
        raise ValueError("قیمت خرید و قیمت فروش نمی‌توانند منفی باشند.")

    if initial_stock < 0 or min_stock < 0:
        raise ValueError("موجودی اولیه و حداقل موجودی نمی‌توانند منفی باشند.")

    if db.query(Product.id).filter(Product.sku == clean_sku).first() is not None:
        raise ValueError(f"کالایی با کد «{clean_sku}» قبلاً ثبت شده است.")

    if clean_barcode is not None:
        if (
            db.query(Product.id)
            .filter(or_(Product.barcode == clean_barcode, Product.sku == clean_barcode))
            .first()
            is not None
        ):
            raise ValueError(f"بارکد «{clean_barcode}» قبلاً برای کالای دیگری ثبت شده است.")

    product = Product(
        sku=clean_sku,
        barcode=clean_barcode,
        name=clean_name,
        category=category.strip() if category and category.strip() else "عمومی",
        unit=unit.strip() if unit and unit.strip() else "عدد",
        cost_price=float(cost_price),
        sale_price=float(sale_price),
        stock_qty=int(initial_stock),
        min_stock=int(min_stock),
        is_active=True,
    )
    db.add(product)
    db.flush()

    if int(initial_stock) > 0:
        movement = StockMovement(
            product_id=product.id,
            actor_id=actor.id,
            movement_type="IN",
            quantity_delta=int(initial_stock),
            stock_before=0,
            stock_after=int(initial_stock),
            note="موجودی اولیه هنگام ثبت کالا",
        )
        db.add(movement)

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="PRODUCT_CREATED",
            entity_type="product",
            entity_id=str(product.id),
            details=(
                f"Created product '{product.sku}' (barcode={product.barcode or '—'}, "
                f"{product.name}) with stock={product.stock_qty}."
            ),
        )
    )
    db.commit()
    db.refresh(product)
    return product


def update_product_info(
    db: Session,
    *,
    actor: User,
    product_id: int,
    name: str,
    barcode: str | None = None,
    category: str | None,
    unit: str | None,
    cost_price: float,
    sale_price: float,
    min_stock: int,
    is_active: bool = True,
) -> Product:
    """Update product details, barcode, pricing, min stock, and active status."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError("کالای مورد نظر یافت نشد.")

    clean_name = name.strip()
    if not clean_name:
        raise ValueError("نام کالا الزامی است.")
    if cost_price < 0 or sale_price < 0 or min_stock < 0:
        raise ValueError("قیمت‌ها و حداقل موجودی نمی‌توانند منفی باشند.")

    clean_barcode = _normalize_barcode(barcode)
    if clean_barcode is not None:
        conflict = (
            db.query(Product.id)
            .filter(
                Product.id != product.id,
                or_(Product.barcode == clean_barcode, Product.sku == clean_barcode),
            )
            .first()
        )
        if conflict is not None:
            raise ValueError(f"بارکد «{clean_barcode}» قبلاً برای کالای دیگری ثبت شده است.")

    product.name = clean_name
    product.barcode = clean_barcode
    product.category = category.strip() if category and category.strip() else "عمومی"
    product.unit = unit.strip() if unit and unit.strip() else "عدد"
    product.cost_price = float(cost_price)
    product.sale_price = float(sale_price)
    product.min_stock = int(min_stock)
    product.is_active = bool(is_active)

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="PRODUCT_UPDATED",
            entity_type="product",
            entity_id=str(product.id),
            details=(
                f"Updated product '{product.sku}' (barcode={product.barcode or '—'}, "
                f"sale={product.sale_price}, min={product.min_stock})."
            ),
        )
    )
    db.commit()
    db.refresh(product)
    return product


def record_stock_movement(
    db: Session,
    *,
    actor: User,
    product_id: int,
    movement_type: str,
    quantity: int,
    note: str | None = None,
) -> StockMovement:
    """Record IN, OUT, or ADJUST stock movement and enforce non-negative stock."""
    if movement_type not in {"IN", "OUT", "ADJUST"}:
        raise ValueError("نوع حرکت انبار نامعتبر است.")

    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError("کالای مورد نظر یافت نشد.")

    before_qty = int(product.stock_qty)
    clean_note = note.strip() if note and note.strip() else None

    if movement_type == "IN":
        if quantity <= 0:
            raise ValueError("مقدار ورود به انبار باید بزرگ‌تر از صفر باشد.")
        delta = int(quantity)
        after_qty = before_qty + delta
    elif movement_type == "OUT":
        if quantity <= 0:
            raise ValueError("مقدار خروج از انبار باید بزرگ‌تر از صفر باشد.")
        delta = -int(quantity)
        after_qty = before_qty + delta
        if after_qty < 0:
            raise ValueError(
                f"موجودی کافی نیست! موجودی فعلی «{product.name}»: {before_qty} {product.unit}"
            )
    else:  # ADJUST: quantity represents target stock level or adjustment delta
        if quantity < 0:
            raise ValueError("موجودی اصلاح‌شده نمی‌تواند منفی باشد.")
        after_qty = int(quantity)
        delta = after_qty - before_qty

    product.stock_qty = after_qty

    movement = StockMovement(
        product_id=product.id,
        actor_id=actor.id,
        movement_type=movement_type,
        quantity_delta=delta,
        stock_before=before_qty,
        stock_after=after_qty,
        note=clean_note,
    )
    db.add(movement)
    db.flush()

    db.add(
        ActivityLog(
            actor_id=actor.id,
            action="STOCK_MOVEMENT_RECORDED",
            entity_type="stock_movement",
            entity_id=str(movement.id),
            details=f"Product '{product.sku}' {movement_type}: {before_qty} -> {after_qty} ({clean_note or '—'}).",
        )
    )
    db.commit()
    db.refresh(movement)
    return movement