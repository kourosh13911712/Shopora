from datetime import datetime, timezone
import uuid
from sqlalchemy.orm import Session

from src.shopora.db.models import (
    ActivityLog,
    Product,
    SaleInvoice,
    SaleInvoiceItem,
    StockMovement,
    User,
)


def _generate_invoice_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_rand = uuid.uuid4().hex[:4].upper()
    return f"INV-{stamp}-{short_rand}"


def create_sale_invoice(
    db: Session,
    *,
    cashier: User,
    items: list[tuple[int, int]],
    payment_method: str = "CARD",
    discount_amount: float = 0.0,
    note: str | None = None,
) -> SaleInvoice:
    """Create a POS sale invoice, deduct stock, log stock movements, and record activity."""
    if payment_method not in {"CASH", "CARD", "TRANSFER"}:
        raise ValueError("روش پرداخت نامعتبر است.")

    if not items:
        raise ValueError("سبد خرید خالی است. حداقل یک کالا اضافه کنید.")

    if discount_amount < 0:
        raise ValueError("مبلغ تخفیف نمی‌تواند منفی باشد.")

    # تجمیع مقادیر تکراری برای یک محصول در سبد خرید
    aggregated_qty: dict[int, int] = {}
    for product_id, qty in items:
        if qty <= 0:
            raise ValueError("تعداد هر کالا در فاکتور باید بزرگ‌تر از صفر باشد.")
        aggregated_qty[product_id] = aggregated_qty.get(product_id, 0) + int(qty)

    subtotal = 0.0
    resolved_lines: list[tuple[Product, int, float, float]] = []

    for product_id, qty in aggregated_qty.items():
        product = db.query(Product).filter(Product.id == product_id).first()
        if product is None or not product.is_active:
            raise ValueError(f"کالای با شناسه #{product_id} یافت نشد یا غیرفعال است.")
        if product.stock_qty < qty:
            raise ValueError(
                f"موجودی «{product.name}» کافی نیست (موجودی: {product.stock_qty}، درخواستی: {qty})."
            )
        unit_price = float(product.sale_price)
        line_total = round(unit_price * qty, 2)
        subtotal += line_total
        resolved_lines.append((product, qty, unit_price, line_total))

    subtotal = round(subtotal, 2)
    clean_discount = round(float(discount_amount), 2)
    if clean_discount > subtotal:
        raise ValueError("مبلغ تخفیف نمی‌تواند بیشتر از جمع کل فاکتور باشد.")

    total_amount = round(subtotal - clean_discount, 2)
    clean_note = note.strip() if note and note.strip() else None

    invoice = SaleInvoice(
        invoice_number=_generate_invoice_number(),
        cashier_id=cashier.id,
        payment_method=payment_method,
        subtotal=subtotal,
        discount_amount=clean_discount,
        total_amount=total_amount,
        note=clean_note,
    )
    db.add(invoice)
    db.flush()

    for product, qty, unit_price, line_total in resolved_lines:
        before_qty = int(product.stock_qty)
        after_qty = before_qty - qty
        product.stock_qty = after_qty

        db.add(
            SaleInvoiceItem(
                invoice_id=invoice.id,
                product_id=product.id,
                quantity=qty,
                unit_price=unit_price,
                line_total=line_total,
            )
        )
        db.add(
            StockMovement(
                product_id=product.id,
                actor_id=cashier.id,
                movement_type="OUT",
                quantity_delta=-qty,
                stock_before=before_qty,
                stock_after=after_qty,
                note=f"فروش در فاکتور {invoice.invoice_number}",
            )
        )

    db.add(
        ActivityLog(
            actor_id=cashier.id,
            action="SALE_INVOICE_CREATED",
            entity_type="sale_invoice",
            entity_id=str(invoice.id),
            details=f"Invoice {invoice.invoice_number} created; total={invoice.total_amount} ({payment_method}).",
        )
    )
    db.commit()
    db.refresh(invoice)
    return invoice