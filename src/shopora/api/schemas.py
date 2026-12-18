from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class LoginResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    department: str | None = None


class ProductCreateRequest(BaseModel):
    sku: str = Field(..., min_length=1)
    barcode: str | None = None
    name: str = Field(..., min_length=1)
    category: str | None = "عمومی"
    unit: str | None = "عدد"
    cost_price: float = Field(0.0, ge=0)
    sale_price: float = Field(0.0, ge=0)
    initial_stock: int = Field(0, ge=0)
    min_stock: int = Field(5, ge=0)


class ProductResponse(BaseModel):
    id: int
    sku: str
    barcode: str | None = None
    name: str
    category: str
    unit: str
    cost_price: float
    sale_price: float
    stock_qty: int
    min_stock: int
    is_active: bool


class StockMovementRequest(BaseModel):
    product_id: int
    movement_type: str = Field(..., description="IN | OUT | ADJUST")
    quantity: int = Field(..., ge=0)
    note: str | None = None


class PosItemInput(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class SaleInvoiceCreateRequest(BaseModel):
    items: list[PosItemInput] = Field(..., min_length=1)
    payment_method: str = Field("CARD", description="CASH | CARD | TRANSFER")
    discount_amount: float = Field(0.0, ge=0)
    note: str | None = None


class SaleInvoiceResponse(BaseModel):
    id: int
    invoice_number: str
    payment_method: str
    subtotal: float
    discount_amount: float
    total_amount: float
    note: str | None = None


class AccountingEntryCreateRequest(BaseModel):
    entry_type: str = Field(..., description="EXPENSE | INCOME")
    category: str | None = "عمومی"
    payment_method: str = Field("CARD", description="CASH | CARD | TRANSFER")
    amount: float = Field(..., gt=0)
    description: str = Field(..., min_length=1)
    reference_code: str | None = None


class AccountingEntryResponse(BaseModel):
    id: int
    entry_type: str
    category: str
    payment_method: str
    amount: float
    description: str
    reference_code: str | None = None