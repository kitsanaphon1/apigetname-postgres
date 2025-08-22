# main.py
import os
from typing import List, Optional
from datetime import date
from decimal import Decimal

from fastapi import FastAPI, Query, HTTPException, Security, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict
from sqlalchemy import (
    String, Text, Date, Numeric, Boolean, ForeignKey, select, BigInteger, text
)
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, relationship, Mapped, mapped_column, sessionmaker, selectinload

# ---------- Database ----------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://user01:P%40ssw0rdmytestdb%4001@192.168.2.76:5432/InsuranceDB-01"
)
engine = create_async_engine(DATABASE_URL, echo=False, pool_pre_ping=True)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

# ---------- Models ----------
class Address(Base):
    __tablename__ = "address"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    line1: Mapped[str] = mapped_column(String(200))
    line2: Mapped[Optional[str]] = mapped_column(String(200))
    subdistrict: Mapped[Optional[str]] = mapped_column(String(100))
    district: Mapped[Optional[str]] = mapped_column(String(100))
    province: Mapped[Optional[str]] = mapped_column(String(100))
    postal_code: Mapped[Optional[str]] = mapped_column(String(10))
    country_code: Mapped[str] = mapped_column(String(2))
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 6))

class Customer(Base):
    __tablename__ = "customer"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(Text)
    national_id: Mapped[Optional[str]] = mapped_column(String(30))
    email: Mapped[Optional[str]] = mapped_column(String(255))
    address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("address.id", onupdate="CASCADE", ondelete="SET NULL")
    )
    policy_number: Mapped[str] = mapped_column(String(64), unique=True)
    policy_type: Mapped[str] = mapped_column(String(30))
    insurer_name: Mapped[str] = mapped_column(String(120))
    product_name: Mapped[Optional[str]] = mapped_column(String(120))
    coverage_summary: Mapped[Optional[str]] = mapped_column(Text)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    premium_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    full_name_ci: Mapped[str] = mapped_column(Text)

    address: Mapped[Optional[Address]] = relationship("Address", lazy="joined")
    phones: Mapped[list["Phone"]] = relationship("Phone", back_populates="customer", lazy="selectin")

class Phone(Base):
    __tablename__ = "phone"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customer.id", onupdate="CASCADE", ondelete="CASCADE")
    )
    phone_number: Mapped[str] = mapped_column(String(30))
    phone_type: Mapped[str] = mapped_column(String(20))
    is_primary: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    customer: Mapped["Customer"] = relationship("Customer", back_populates="phones")

# ---------- Schemas (Pydantic v2) ----------
class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    line1: str
    line2: Optional[str] = None
    subdistrict: Optional[str] = None
    district: Optional[str] = None
    province: Optional[str] = None
    postal_code: Optional[str] = None
    country_code: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class PhoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    phone_number: str
    phone_type: str
    is_primary: bool

class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    first_name: str
    last_name: str
    full_name: str
    national_id: Optional[str] = None
    email: Optional[str] = None
    policy_number: str
    policy_type: str
    insurer_name: str
    product_name: Optional[str] = None
    coverage_summary: Optional[str] = None
    start_date: date
    end_date: date
    status: str
    premium_amount: float           # cast จาก Decimal
    currency: str
    address: Optional[AddressOut] = None
    phones: List[PhoneOut] = []

# ---------- App & Docs ----------
tags_metadata = [
    {"name": "Customers", "description": "ค้นหาและเข้าถึงข้อมูลลูกค้า รวม Address + Phones"},
]
app = FastAPI(
    title="Insurance Customer Search API",
    version="1.0.0",
    description=(
        "API ค้นหาลูกค้าด้วยชื่อ (case-insensitive) และดึง Address + Phones มาพร้อมกัน\n"
        "- Swagger: /docs\n- ReDoc: /redoc\n- OpenAPI: /openapi.json"
    ),
    openapi_tags=tags_metadata,
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS (ปรับ origin ตามที่คุณใช้จริง)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

# ---------- API Key Security ----------
API_KEY = os.getenv("API_KEY", "dev-key")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

async def require_api_key(x_api_key: str = Security(api_key_header)):
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return x_api_key

# ---------- Dependency ----------
async def get_session():
    async with AsyncSessionLocal() as session:
        yield session

# ---------- Helpers ----------
def dec_to_float(x: Optional[Decimal]) -> Optional[float]:
    return float(x) if x is not None else None

# ---------- Health ----------
@app.get("/health", tags=["Health"])
async def health():
    return {"ok": True}

# ---------- REST Endpoint ----------
@app.get(
    "/customers/search",
    response_model=List[CustomerOut],
    tags=["Customers"],
    summary="ค้นหาลูกค้าด้วยชื่อ (ดึง Address + Phones)",
)
async def search_customers(
    name: str = Query(..., min_length=1, description="ชื่อ-นามสกุล (บางส่วนก็ได้)"),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None, description="ACTIVE / EXPIRED / ..."),
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    term = name.strip().lower()
    stmt = (
        select(Customer)
        .options(selectinload(Customer.phones), selectinload(Customer.address))
        .where(Customer.full_name_ci.contains(term))
        .order_by(Customer.last_name.asc(), Customer.first_name.asc())
        .limit(limit).offset(offset)
    )
    if status:
        stmt = stmt.where(Customer.status == status)
    res = await session.execute(stmt)
    rows = res.scalars().unique().all()

    # แปลง Decimal -> float ให้ชัวร์ (โดยเฉพาะ premium_amount, lat/long)
    out: List[CustomerOut] = []
    for c in rows:
        addr = None
        if c.address:
            addr = AddressOut(
                id=c.address.id, line1=c.address.line1, line2=c.address.line2,
                subdistrict=c.address.subdistrict, district=c.address.district,
                province=c.address.province, postal_code=c.address.postal_code,
                country_code=c.address.country_code,
                latitude=dec_to_float(c.address.latitude),
                longitude=dec_to_float(c.address.longitude),
            )
        phones = [PhoneOut(id=p.id, phone_number=p.phone_number, phone_type=p.phone_type, is_primary=bool(p.is_primary)) for p in c.phones]
        out.append(CustomerOut(
            id=c.id, first_name=c.first_name, last_name=c.last_name, full_name=c.full_name,
            national_id=c.national_id, email=c.email, policy_number=c.policy_number,
            policy_type=c.policy_type, insurer_name=c.insurer_name,
            product_name=c.product_name, coverage_summary=c.coverage_summary,
            start_date=c.start_date, end_date=c.end_date,
            status=c.status, premium_amount=dec_to_float(c.premium_amount) or 0.0,
            currency=c.currency, address=addr, phones=phones
        ))
    return out

# ---------- GraphQL (Strawberry) ----------
import strawberry
from strawberry.fastapi import GraphQLRouter

@strawberry.type
class AddressGQL:
    id: int
    line1: str
    line2: Optional[str]
    subdistrict: Optional[str]
    district: Optional[str]
    province: Optional[str]
    postal_code: Optional[str]
    country_code: str
    latitude: Optional[float]
    longitude: Optional[float]

@strawberry.type
class PhoneGQL:
    id: int
    phone_number: str
    phone_type: str
    is_primary: bool

@strawberry.type
class CustomerGQL:
    id: int
    first_name: str
    last_name: str
    full_name: str
    national_id: Optional[str]
    email: Optional[str]
    policy_number: str
    policy_type: str
    insurer_name: str
    product_name: Optional[str]
    coverage_summary: Optional[str]
    start_date: str
    end_date: str
    status: str
    premium_amount: float
    currency: str
    address: Optional[AddressGQL]
    phones: List[PhoneGQL]

@strawberry.type
class Query:
    @strawberry.field
    async def customers(
        self, name: str, status: Optional[str] = None, limit: int = 20, offset: int = 0
    ) -> List[CustomerGQL]:
        async with AsyncSessionLocal() as session:
            term = name.strip().lower()
            stmt = (
                select(Customer)
                .options(selectinload(Customer.phones), selectinload(Customer.address))
                .where(Customer.full_name_ci.contains(term))
                .order_by(Customer.last_name.asc(), Customer.first_name.asc())
                .limit(limit).offset(offset)
            )
            if status:
                stmt = stmt.where(Customer.status == status)
            res = await session.execute(stmt)
            rows = res.scalars().unique().all()

            out: List[CustomerGQL] = []
            for c in rows:
                addr = None
                if c.address:
                    addr = AddressGQL(
                        id=c.address.id, line1=c.address.line1, line2=c.address.line2,
                        subdistrict=c.address.subdistrict, district=c.address.district,
                        province=c.address.province, postal_code=c.address.postal_code,
                        country_code=c.address.country_code,
                        latitude=dec_to_float(c.address.latitude),
                        longitude=dec_to_float(c.address.longitude),
                    )
                phones = [PhoneGQL(id=p.id, phone_number=p.phone_number, phone_type=p.phone_type, is_primary=bool(p.is_primary)) for p in c.phones]
                out.append(CustomerGQL(
                    id=c.id, first_name=c.first_name, last_name=c.last_name, full_name=c.full_name,
                    national_id=c.national_id, email=c.email, policy_number=c.policy_number,
                    policy_type=c.policy_type, insurer_name=c.insurer_name,
                    product_name=c.product_name, coverage_summary=c.coverage_summary,
                    start_date=str(c.start_date), end_date=str(c.end_date),
                    status=c.status, premium_amount=dec_to_float(c.premium_amount) or 0.0,
                    currency=c.currency, address=addr, phones=phones
                ))
            return out

schema = strawberry.Schema(query=Query)
app.include_router(GraphQLRouter(schema), prefix="/graphql")
