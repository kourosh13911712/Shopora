import os
import sqlite3
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from src.shopora.core.config import DATA_DIR, DATABASE_URL

DATA_DIR.mkdir(parents=True, exist_ok=True)
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_password_reset_columns() -> None:
    db_file = DATA_DIR / "shopora.db"
    if not db_file.exists():
        return
    conn = sqlite3.connect(str(db_file))
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(password_reset_requests)").fetchall()}
        if not cols:
            return
        alter_statements = {
            "manager_reviewed_by_id": "ALTER TABLE password_reset_requests ADD COLUMN manager_reviewed_by_id INTEGER",
            "manager_note": "ALTER TABLE password_reset_requests ADD COLUMN manager_note TEXT",
            "manager_forwarded_at": "ALTER TABLE password_reset_requests ADD COLUMN manager_forwarded_at DATETIME",
            "rejection_reason": "ALTER TABLE password_reset_requests ADD COLUMN rejection_reason TEXT",
        }
        for col_name, stmt in alter_statements.items():
            if col_name not in cols:
                conn.execute(stmt)
        conn.commit()
    finally:
        conn.close()

def ensure_product_barcode_column() -> None:
    db_file = DATA_DIR / "shopora.db"
    if not db_file.exists():
        return
    conn = sqlite3.connect(str(db_file))
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()}
        if not cols:
            return
        if "barcode" not in cols:
            conn.execute("ALTER TABLE products ADD COLUMN barcode VARCHAR(128)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_products_barcode ON products (barcode)")
        conn.commit()
    finally:
        conn.close()
