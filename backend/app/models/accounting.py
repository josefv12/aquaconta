import uuid
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Numeric, SmallInteger, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base

class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="COP")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="America/Bogota")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("id", "base_currency"),)

class AccountingPeriod(Base):
    __tablename__ = "accounting_periods"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    period_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    period_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("business_id", "period_year", "period_month"), UniqueConstraint("business_id", "id"), CheckConstraint("period_year BETWEEN 2000 AND 2200"), CheckConstraint("period_month BETWEEN 1 AND 12"), CheckConstraint("status IN ('OPEN','REVIEW','CLOSED','REOPENED')"))

class ChartOfAccount(Base):
    __tablename__ = "chart_of_accounts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    account_type: Mapped[str] = mapped_column(String(24), nullable=False)
    normal_balance: Mapped[str] = mapped_column(String(1), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    liquidity_classification: Mapped[str | None] = mapped_column(String(16))
    cash_flow_activity: Mapped[str] = mapped_column(String(16), nullable=False, default="OPERATING")
    is_inventory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_postable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    __table_args__ = (UniqueConstraint("business_id", "code"), UniqueConstraint("business_id", "id"), ForeignKeyConstraint(["business_id", "parent_id"], ["chart_of_accounts.business_id", "chart_of_accounts.id"]), CheckConstraint("account_type IN ('ASSET','LIABILITY','EQUITY','REVENUE','EXPENSE','PRODUCTION_COST','COST_OF_SALES')"), CheckConstraint("normal_balance IN ('D','C')"), CheckConstraint("liquidity_classification IS NULL OR liquidity_classification IN ('CURRENT','NON_CURRENT')"), CheckConstraint("cash_flow_activity IN ('OPERATING','INVESTING','FINANCING')"), CheckConstraint("account_type IN ('ASSET','LIABILITY') OR (liquidity_classification IS NULL AND is_inventory = FALSE)"))

class ProductionCycleMirror(Base):
    __tablename__ = "production_cycles_mirror"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    source_cycle_id: Mapped[str] = mapped_column(String(100), nullable=False)
    source_tank_id: Mapped[str | None] = mapped_column(String(100))
    cycle_code: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    stocking_date: Mapped[date | None] = mapped_column(Date)
    closing_date: Mapped[date | None] = mapped_column(Date)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("business_id", "source_cycle_id"), UniqueConstraint("business_id", "id"))

class Voucher(Base):
    __tablename__ = "accounting_vouchers"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    voucher_number: Mapped[int] = mapped_column(nullable=False)
    voucher_type: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    source_system: Mapped[str | None] = mapped_column(String(40))
    source_event_id: Mapped[str | None] = mapped_column(String(120))
    third_party_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    external_reference: Mapped[str | None] = mapped_column(String(120))
    reversal_of_voucher_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("business_id", "voucher_number"), UniqueConstraint("business_id", "id"), CheckConstraint("voucher_type IN ('GENERAL','RECEIPT','PAYMENT','TRANSFER','ADJUSTMENT','REVERSAL','CLOSING')"), CheckConstraint("status IN ('DRAFT','POSTED','REVERSED','VOID')"), ForeignKeyConstraint(["business_id", "third_party_id"], ["third_parties.business_id", "third_parties.id"]), ForeignKeyConstraint(["business_id", "reversal_of_voucher_id"], ["accounting_vouchers.business_id", "accounting_vouchers.id"]))

class JournalEntry(Base):
    __tablename__ = "journal_entries"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False)
    voucher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    accounting_period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("business_id", "id"), ForeignKeyConstraint(["business_id", "voucher_id"], ["accounting_vouchers.business_id", "accounting_vouchers.id"]), ForeignKeyConstraint(["business_id", "accounting_period_id"], ["accounting_periods.business_id", "accounting_periods.id"]))

class JournalEntryLine(Base):
    __tablename__ = "journal_entry_lines"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    journal_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    production_cycle_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    memo: Mapped[str | None] = mapped_column(Text)
    debit: Mapped[Decimal] = mapped_column(Numeric(18,2), nullable=False, default=Decimal("0"))
    credit: Mapped[Decimal] = mapped_column(Numeric(18,2), nullable=False, default=Decimal("0"))
    __table_args__ = (UniqueConstraint("journal_entry_id", "line_number"), ForeignKeyConstraint(["business_id", "journal_entry_id"], ["journal_entries.business_id", "journal_entries.id"]), ForeignKeyConstraint(["business_id", "account_id"], ["chart_of_accounts.business_id", "chart_of_accounts.id"]), ForeignKeyConstraint(["business_id", "production_cycle_id"], ["production_cycles_mirror.business_id", "production_cycles_mirror.id"]), CheckConstraint("line_number > 0"), CheckConstraint("debit >= 0 AND credit >= 0"), CheckConstraint("(debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)"))
