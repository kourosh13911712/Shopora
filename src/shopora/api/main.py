from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session

from src.shopora.api.deps import get_actor, get_db
from src.shopora.api.schemas import (
    AccountingEntryCreateRequest,
    AccountingEntryResponse,
    LoginRequest,
    LoginResponse,
    ProductCreateRequest,
    ProductResponse,
    SaleInvoiceCreateRequest,
    SaleInvoiceResponse,
    StockMovementRequest,
)
from src.shopora.db.models import AccountingEntry, Product, SaleInvoice, User
from src.shopora.db.session import Base, engine
from src.shopora.modules.accounting.service import (
    create_accounting_entry,
    get_financial_summary,
)
from src.shopora.modules.auth_users.service import authenticate_user
from src.shopora.modules.inventory.service import create_product, record_stock_movement
from src.shopora.modules.pos.service import create_sale_invoice

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Shopora API", version="0.1.0")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    try:
        user = authenticate_user(db, username=payload.username, password=payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return LoginResponse(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        department=user.department,
    )


@app.get("/products", response_model=list[ProductResponse])
def list_products(
    _actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[ProductResponse]:
    products = db.query(Product).order_by(Product.id.desc()).all()
    return [
        ProductResponse(
            id=p.id,
            sku=p.sku,
            barcode=p.barcode,
            name=p.name,
            category=p.category,
            unit=p.unit,
            cost_price=p.cost_price,
            sale_price=p.sale_price,
            stock_qty=p.stock_qty,
            min_stock=p.min_stock,
            is_active=p.is_active,
        )
        for p in products
    ]


@app.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def add_product(
    payload: ProductCreateRequest,
    actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> ProductResponse:
    try:
        p = create_product(
            db,
            actor=actor,
            sku=payload.sku,
            barcode=payload.barcode,
            name=payload.name,
            category=payload.category,
            unit=payload.unit,
            cost_price=payload.cost_price,
            sale_price=payload.sale_price,
            initial_stock=payload.initial_stock,
            min_stock=payload.min_stock,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ProductResponse(
        id=p.id,
        sku=p.sku,
        barcode=p.barcode,
        name=p.name,
        category=p.category,
        unit=p.unit,
        cost_price=p.cost_price,
        sale_price=p.sale_price,
        stock_qty=p.stock_qty,
        min_stock=p.min_stock,
        is_active=p.is_active,
    )


@app.post("/inventory/movements")
def add_stock_movement(
    payload: StockMovementRequest,
    actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    try:
        mv = record_stock_movement(
            db,
            actor=actor,
            product_id=payload.product_id,
            movement_type=payload.movement_type,
            quantity=payload.quantity,
            note=payload.note,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "id": mv.id,
        "product_id": mv.product_id,
        "movement_type": mv.movement_type,
        "quantity_delta": mv.quantity_delta,
        "stock_before": mv.stock_before,
        "stock_after": mv.stock_after,
    }


@app.get("/pos/invoices", response_model=list[SaleInvoiceResponse])
def list_invoices(
    _actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[SaleInvoiceResponse]:
    invoices = db.query(SaleInvoice).order_by(SaleInvoice.id.desc()).limit(100).all()
    return [
        SaleInvoiceResponse(
            id=inv.id,
            invoice_number=inv.invoice_number,
            payment_method=inv.payment_method,
            subtotal=inv.subtotal,
            discount_amount=inv.discount_amount,
            total_amount=inv.total_amount,
            note=inv.note,
        )
        for inv in invoices
    ]


@app.post("/pos/invoices", response_model=SaleInvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: SaleInvoiceCreateRequest,
    actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> SaleInvoiceResponse:
    try:
        inv = create_sale_invoice(
            db,
            cashier=actor,
            items=[(item.product_id, item.quantity) for item in payload.items],
            payment_method=payload.payment_method,
            discount_amount=payload.discount_amount,
            note=payload.note,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return SaleInvoiceResponse(
        id=inv.id,
        invoice_number=inv.invoice_number,
        payment_method=inv.payment_method,
        subtotal=inv.subtotal,
        discount_amount=inv.discount_amount,
        total_amount=inv.total_amount,
        note=inv.note,
    )


@app.get("/accounting/summary")
def accounting_summary(
    _actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> dict[str, float | int]:
    summary = get_financial_summary(db)
    return {
        "sales_total": summary.sales_total,
        "other_income_total": summary.other_income_total,
        "expense_total": summary.expense_total,
        "gross_income": summary.gross_income,
        "net_profit": summary.net_profit,
        "cash_sales": summary.cash_sales,
        "card_sales": summary.card_sales,
        "transfer_sales": summary.transfer_sales,
        "invoice_count": summary.invoice_count,
        "entry_count": summary.entry_count,
    }


@app.get("/accounting/entries", response_model=list[AccountingEntryResponse])
def list_accounting_entries(
    _actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> list[AccountingEntryResponse]:
    entries = db.query(AccountingEntry).order_by(AccountingEntry.id.desc()).limit(100).all()
    return [
        AccountingEntryResponse(
            id=e.id,
            entry_type=e.entry_type,
            category=e.category,
            payment_method=e.payment_method,
            amount=e.amount,
            description=e.description,
            reference_code=e.reference_code,
        )
        for e in entries
    ]


@app.post("/accounting/entries", response_model=AccountingEntryResponse, status_code=status.HTTP_201_CREATED)
def add_accounting_entry(
    payload: AccountingEntryCreateRequest,
    actor: User = Depends(get_actor),
    db: Session = Depends(get_db),
) -> AccountingEntryResponse:
    try:
        entry = create_accounting_entry(
            db,
            actor=actor,
            entry_type=payload.entry_type,
            category=payload.category,
            payment_method=payload.payment_method,
            amount=payload.amount,
            description=payload.description,
            reference_code=payload.reference_code,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return AccountingEntryResponse(
        id=entry.id,
        entry_type=entry.entry_type,
        category=entry.category,
        payment_method=entry.payment_method,
        amount=entry.amount,
        description=entry.description,
        reference_code=entry.reference_code,
    )