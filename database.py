from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Enum, Text,
    ForeignKey, UniqueConstraint, Index, Boolean, create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker


engine = create_engine(
    "sqlite:///./inventory.db",
    connect_args={"check_same_thread": False},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


# ---------- Enumeraciones ----------

class SourceName(str, PyEnum):
    SHOPIFY = "shopify"
    HOLDED  = "holded"
    GSHEETS = "gsheets"


class DiscrepancyStatus(str, PyEnum):
    ACTIVE   = "active"
    RESOLVED = "resolved"
    IGNORED  = "ignored"


class SyncRunStatus(str, PyEnum):
    SUCCESS        = "success"
    PARTIAL        = "partial"   # at least one source failed
    FAILED         = "failed"    # all sources failed


# ---------- Modelos ORM ----------

class Product(Base):
    """Registro maestro de productos. El SKU es el identificador universal."""
    __tablename__ = "products"

    id         = Column(Integer, primary_key=True, index=True)
    sku        = Column(String(100), unique=True, nullable=False, index=True)
    name       = Column(String(255), nullable=True)
    shopify_id = Column(String(100), nullable=True)
    holded_id  = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    snapshots     = relationship("InventorySnapshot", back_populates="product",
                                 cascade="all, delete-orphan")
    discrepancies = relationship("Discrepancy", back_populates="product",
                                 cascade="all, delete-orphan")


class InventorySnapshot(Base):
    """Lectura puntual de stock para un SKU y una fuente en un momento dado."""
    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        Index("ix_snap_sku_source_ts", "product_id", "source", "captured_at"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    product_id  = Column(Integer, ForeignKey("products.id"), nullable=False)
    source      = Column(Enum(SourceName), nullable=False)
    quantity    = Column(Float, nullable=False)
    sync_run_id = Column(Integer, ForeignKey("sync_runs.id"), nullable=True)
    captured_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    product  = relationship("Product", back_populates="snapshots")
    sync_run = relationship("SyncRun", back_populates="snapshots")


class Discrepancy(Base):
    """Diferencia detectada entre dos fuentes para el mismo SKU."""
    __tablename__ = "discrepancies"
    __table_args__ = (
        Index("ix_disc_status_product", "status", "product_id"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    product_id  = Column(Integer, ForeignKey("products.id"), nullable=False)
    source_a    = Column(Enum(SourceName), nullable=False)
    qty_a       = Column(Float, nullable=False)
    source_b    = Column(Enum(SourceName), nullable=False)
    qty_b       = Column(Float, nullable=False)
    delta       = Column(Float, nullable=False)
    recommendation = Column(Text, nullable=True)
    first_seen  = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen   = Column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    status      = Column(Enum(DiscrepancyStatus), default=DiscrepancyStatus.ACTIVE,
                         nullable=False)

    product = relationship("Product", back_populates="discrepancies")


class SyncRun(Base):
    """Registro de cada ejecución del análisis: cuándo, resultado, errores."""
    __tablename__ = "sync_runs"

    id              = Column(Integer, primary_key=True, index=True)
    started_at      = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at     = Column(DateTime, nullable=True)
    status          = Column(Enum(SyncRunStatus), nullable=True)
    shopify_ok      = Column(Boolean, nullable=True)
    holded_ok       = Column(Boolean, nullable=True)
    gsheets_ok      = Column(Boolean, nullable=True)
    shopify_error   = Column(Text, nullable=True)
    holded_error    = Column(Text, nullable=True)
    gsheets_error   = Column(Text, nullable=True)
    products_found  = Column(Integer, default=0)
    discrepancies_found   = Column(Integer, default=0)
    discrepancies_resolved = Column(Integer, default=0)
    triggered_by    = Column(String(50), default="scheduler")  # "scheduler" | "manual"

    snapshots = relationship("InventorySnapshot", back_populates="sync_run")


# ---------- Helpers ----------

def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
