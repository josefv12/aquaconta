import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKeyConstraint, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class FinancialDocument(Base):
    __tablename__ = "financial_documents"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    third_party_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    source_voucher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    document_number: Mapped[str] = mapped_column(String(120), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    original_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("business_id","id"), UniqueConstraint("business_id","source_voucher_id"), UniqueConstraint("business_id","kind","document_number"), ForeignKeyConstraint(["business_id","third_party_id"],["third_parties.business_id","third_parties.id"]), ForeignKeyConstraint(["business_id","source_voucher_id"],["accounting_vouchers.business_id","accounting_vouchers.id"]), CheckConstraint("kind IN ('RECEIVABLE','PAYABLE')"), CheckConstraint("original_amount > 0"), CheckConstraint("due_date >= issue_date"))

class PaymentApplication(Base):
    __tablename__ = "payment_applications"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    financial_document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payment_voucher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18,2), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    memo: Mapped[str | None] = mapped_column(String(500))
    __table_args__ = (UniqueConstraint("business_id","id"), ForeignKeyConstraint(["business_id","financial_document_id"],["financial_documents.business_id","financial_documents.id"]), ForeignKeyConstraint(["business_id","payment_voucher_id"],["accounting_vouchers.business_id","accounting_vouchers.id"]), CheckConstraint("amount > 0"))
