import os
import time
import logging
from typing import List, Optional
from datetime import date
from decimal import Decimal
from enum import Enum

from fastapi import (
    FastAPI, Request, Response, Query, HTTPException,
    Security, Depends, Path, status
)
from fastapi.routing import APIRoute
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, constr, Field
from sqlalchemy import (
    String, Text, Date, Numeric, Boolean, ForeignKey, select,
    BigInteger, text, delete as sqla_delete, Computed
)
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import (
    declarative_base, relationship, Mapped, mapped_column,
    sessionmaker, selectinload
)
from sqlalchemy.exc import IntegrityError

# ---------- Logging ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
)
logger = logging.getLogger("request_logger")

# ---------- Database ----------
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://user01:P%40ssw0rdmytestdb%4001@192.168.2.50:5432/InsuranceDB-01"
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

    full_name: Mapped[str] = mapped_column(
        Text, Computed("(first_name || ' ' || last_name)", persisted=True), nullable=False
    )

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

    full_name_ci: Mapped[str] = mapped_column(
        Text, Computed("lower(first_name || ' ' || last_name)", persisted=True), nullable=False
    )

    address: Mapped[Optional[Address]] = relationship("Address", lazy="joined")
    phones: Mapped[list["Phone"]] = relationship(
        "Phone", back_populates="customer", lazy="selectin", cascade="all, delete-orphan"
    )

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
    premium_amount: float
    currency: str
    address: Optional[AddressOut] = None
    phones: List[PhoneOut] = Field(default_factory=list)

class DeleteResultOut(BaseModel):
    deleted: bool
    id: int
    message: str = "Customer deleted"

# ---------- Input Schemas ----------
class AddressIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    line1: str
    line2: Optional[str] = None
    subdistrict: Optional[str] = None
    district: Optional[str] = None
    province: Optional[str] = None
    postal_code: Optional[str] = None
    country_code: constr(strip_whitespace=True, to_upper=True, min_length=2, max_length=2) = "TH"
    latitude: Optional[float] = None
    longitude: Optional[float] = None

class PhoneIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    phone_number: str
    phone_type: str
    is_primary: bool = False

class CustomerCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    first_name: str
    last_name: str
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
    premium_amount: float
    currency: constr(strip_whitespace=True, to_upper=True, min_length=3, max_length=3)
    address: Optional[AddressIn] = None
    phones: List[PhoneIn] = Field(default_factory=list)

class CustomerUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    national_id: Optional[str] = None
    email: Optional[str] = None
    policy_number: Optional[str] = None
    policy_type: Optional[str] = None
    insurer_name: Optional[str] = None
    product_name: Optional[str] = None
    coverage_summary: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[str] = None
    premium_amount: Optional[float] = None
    currency: Optional[constr(strip_whitespace=True, to_upper=True, min_length=3, max_length=3)] = None
    address: Optional[AddressIn] = None
    phones: Optional[List[PhoneIn]] = None

# ---------- PolicyType mapping (TH → code) ----------
class PolicyType(str, Enum):
    LIFE = "LIFE"
    HEALTH = "HEALTH"
    PA = "PA"
    AUTO = "AUTO"

POLICY_TYPE_MAP = {
    "ประกันชีวิต": PolicyType.LIFE,
    "ประกันสุขภาพ": PolicyType.HEALTH,
    "ประกันอุบัติเหตุ": PolicyType.PA,
    "ประกันรถยนต์": PolicyType.AUTO,
}

def normalize_policy_type(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.strip()
    mapped = POLICY_TYPE_MAP.get(v, v)
    return mapped.value if isinstance(mapped, PolicyType) else mapped

# ---------- App & Docs ----------
tags_metadata = [
    {"name": "Customers", "description": "ค้นหาและเข้าถึงข้อมูลลูกค้า รวม Address + Phones"},
]
app = FastAPI(
    title="Insurance Customer Search API",
    version="1.2.3",
    description=(
        "API ค้นหาลูกค้าด้วยชื่อ (case-insensitive) และดึง Address + Phones มาพร้อมกัน\n"
        "- Swagger: /docs\n- ReDoc: /redoc\n- OpenAPI: /openapi.json"
    ),
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
)

# --- Global CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

# --- API Key Security ---
API_KEY = os.getenv("API_KEY", "dev-key")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

async def require_api_key(x_api_key: str = Security(api_key_header)):
    if not x_api_key or x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return x_api_key

# --- DB Dependency ---
async def get_session():
    async with AsyncSessionLocal() as session:
        yield session

# --- Helpers ---
ALLOWED_PHONE_TYPES = {"MOBILE", "HOME", "WORK", "OTHER"}

def dec_to_float(x: Optional[Decimal]) -> Optional[float]:
    return float(x) if x is not None else None

def norm_phone_type(v: str) -> str:
    up = (v or "").strip().upper()
    if up not in ALLOWED_PHONE_TYPES:
        raise HTTPException(status_code=422, detail=f"phone_type must be one of {sorted(ALLOWED_PHONE_TYPES)}")
    return up

def _validate_phones_payload(phones: List[PhoneIn]):
    seen = set()
    primaries = 0
    for ph in phones:
        num = (ph.phone_number or "").strip()
        if num in seen:
            raise HTTPException(status_code=422, detail=f"duplicated phone_number: {num}")
        seen.add(num)
        if ph.is_primary:
            primaries += 1
    if primaries > 1:
        raise HTTPException(status_code=422, detail="only one primary phone is allowed")

def _validate_dates(start_date: date, end_date: date):
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be <= end_date")

# --- LoggingRoute (log method, path, body, status, time) ---
class LoggingRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()
        async def custom_handler(request: Request) -> Response:
            try:
                body_bytes = await request.body()
                body_text = body_bytes.decode("utf-8") if body_bytes else ""
            except Exception as e:
                body_text = f"<read body error: {e}>"

            logger.info(f"[REQUEST] {request.method} {request.url.path} body={body_text}")
            start = time.time()
            response: Response = await original(request)
            dur_ms = (time.time() - start) * 1000.0
            logger.info(f"[RESPONSE] {request.method} {request.url.path} status={response.status_code} time_ms={dur_ms:.2f}")
            return response
        return custom_handler

# ใช้กับทุกเส้นทางของแอปนี้ (ถ้าอยากจำกัดเฉพาะบางกลุ่ม ใช้ APIRouter แยกได้)
app.router.route_class = LoggingRoute

# ---------- Health ----------
@app.get("/health", tags=["Health"])
async def health():
    return {"ok": True}

# ---------- REST Endpoint (Search) ----------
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
        phones = [
            PhoneOut(
                id=p.id, phone_number=p.phone_number, phone_type=p.phone_type, is_primary=bool(p.is_primary)
            ) for p in c.phones
        ]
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

# ---------- REST Endpoints (Create / Update / Delete) ----------
@app.post(
    "/customers",
    response_model=CustomerOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Customers"],
    summary="สร้างลูกค้าใหม่ (รองรับ address + phones)"
)
async def create_customer(
    payload: CustomerCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    _validate_dates(payload.start_date, payload.end_date)
    _validate_phones_payload(payload.phones)

    try:
        # Create or attach address
        addr_obj: Optional[Address] = None
        if payload.address:
            addr_obj = Address(
                line1=payload.address.line1,
                line2=payload.address.line2,
                subdistrict=payload.address.subdistrict,
                district=payload.address.district,
                province=payload.address.province,
                postal_code=payload.address.postal_code,
                country_code=payload.address.country_code,
                latitude=Decimal(str(payload.address.latitude)) if payload.address.latitude is not None else None,
                longitude=Decimal(str(payload.address.longitude)) if payload.address.longitude is not None else None,
            )
            session.add(addr_obj)
            await session.flush()

        # normalize fields
        first_name = payload.first_name.strip()
        last_name = payload.last_name.strip()
        policy_type_norm = normalize_policy_type(payload.policy_type)

        cust = Customer(
            first_name=first_name,
            last_name=last_name,
            national_id=payload.national_id,
            email=payload.email,
            address_id=addr_obj.id if addr_obj else None,
            policy_number=payload.policy_number,
            policy_type=policy_type_norm,
            insurer_name=payload.insurer_name,
            product_name=payload.product_name,
            coverage_summary=payload.coverage_summary,
            start_date=payload.start_date,
            end_date=payload.end_date,
            status=payload.status,
            premium_amount=Decimal(str(payload.premium_amount)),
            currency=payload.currency,
        )
        session.add(cust)
        await session.flush()

        # phones
        for ph in payload.phones:
            session.add(Phone(
                customer_id=cust.id,
                phone_number=ph.phone_number.strip(),
                phone_type=norm_phone_type(ph.phone_type),
                is_primary=bool(ph.is_primary),
            ))

        await session.commit()

    except IntegrityError as e:
        await session.rollback()
        msg = str(e.orig)
        if "policy_number" in msg or "uq_customer_policy_number" in msg:
            raise HTTPException(
                status_code=409,
                detail=f"policy_number '{payload.policy_number}' already exists"
            )
        raise HTTPException(status_code=409, detail=f"Integrity error: {msg}")

    # reload with relationships
    await session.refresh(cust)
    cust = (
        (await session.execute(
            select(Customer)
            .options(selectinload(Customer.phones), selectinload(Customer.address))
            .where(Customer.id == cust.id)
        )).scalars().first()
    )
    response.headers["Location"] = f"/customers/{cust.id}"
    return _to_customer_out(cust)

@app.put(
    "/customers/{customer_id}",
    response_model=CustomerOut,
    tags=["Customers"],
    summary="อัปเดตข้อมูลลูกค้าแบบแทนที่ (ถ้า payload มี phones จะสลับทั้งชุด)"
)
async def update_customer(
    customer_id: int = Path(..., ge=1),
    payload: CustomerUpdate = ...,
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    cust = await _get_customer_or_404(session, customer_id)

    new_start = payload.start_date or cust.start_date
    new_end = payload.end_date or cust.end_date
    _validate_dates(new_start, new_end)

    try:
        if payload.first_name is not None:
            cust.first_name = payload.first_name.strip()
        if payload.last_name is not None:
            cust.last_name = payload.last_name.strip()

        if payload.policy_type is not None:
            cust.policy_type = normalize_policy_type(payload.policy_type)

        for fld in [
            "national_id","email","insurer_name",
            "product_name","coverage_summary","status","currency"
        ]:
            val = getattr(payload, fld)
            if val is not None:
                setattr(cust, fld, val)

        if payload.policy_number is not None and payload.policy_number != cust.policy_number:
            exists = await session.scalar(
                select(Customer.id).where(Customer.policy_number == payload.policy_number)
            )
            if exists:
                raise HTTPException(
                    status_code=409,
                    detail=f"policy_number '{payload.policy_number}' already exists"
                )
            cust.policy_number = payload.policy_number

        if payload.start_date is not None:
            cust.start_date = payload.start_date
        if payload.end_date is not None:
            cust.end_date = payload.end_date
        if payload.premium_amount is not None:
            cust.premium_amount = Decimal(str(payload.premium_amount))

        if payload.address is not None:
            addr = await session.get(Address, cust.address_id) if cust.address_id else None
            if addr is None:
                addr = Address()
                session.add(addr)
                await session.flush()
                cust.address_id = addr.id
            for f in ("line1","line2","subdistrict","district","province","postal_code","country_code"):
                setattr(addr, f, getattr(payload.address, f))
            addr.latitude  = Decimal(str(payload.address.latitude)) if payload.address.latitude is not None else None
            addr.longitude = Decimal(str(payload.address.longitude)) if payload.address.longitude is not None else None

        if payload.phones is not None:
            _validate_phones_payload(payload.phones)
            await session.execute(sqla_delete(Phone).where(Phone.customer_id == cust.id))
            for ph in payload.phones:
                session.add(Phone(
                    customer_id=cust.id,
                    phone_number=ph.phone_number.strip(),
                    phone_type=norm_phone_type(ph.phone_type),
                    is_primary=bool(ph.is_primary),
                ))

        await session.commit()

    except IntegrityError as e:
        await session.rollback()
        msg = str(e.orig)
        if "policy_number" in msg or "uq_customer_policy_number" in msg:
            raise HTTPException(status_code=409, detail="policy_number already exists")
        raise HTTPException(status_code=409, detail=f"Integrity error: {msg}")

    cust = (
        (await session.execute(
            select(Customer)
            .options(selectinload(Customer.phones), selectinload(Customer.address))
            .where(Customer.id == cust.id)
        )).scalars().first()
    )
    return _to_customer_out(cust)

# ---- shared delete logic ----
async def _perform_delete_customer(session: AsyncSession, customer_id: int) -> DeleteResultOut:
    cust = await _get_customer_or_404(session, customer_id)
    await session.execute(sqla_delete(Phone).where(Phone.customer_id == cust.id))
    await session.delete(cust)
    await session.commit()
    return DeleteResultOut(deleted=True, id=customer_id, message="Customer deleted")

@app.delete(
    "/customers/{customer_id}",
    status_code=204,
    tags=["Customers"],
    summary="ลบลูกค้าพร้อมเบอร์โทร (Address จะไม่ถูกลบ ถ้าลูกค้าคนอื่นใช้ร่วมกัน)"
)
async def delete_customer(
    customer_id: int = Path(..., ge=1),
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    await _perform_delete_customer(session, customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@app.delete(
    "/customers/{customer_id}/delete-json",
    response_model=DeleteResultOut,
    status_code=200,
    tags=["Customers"],
    summary="ลบลูกค้า (สำหรับ GraphQL) และคืนผลลัพธ์เป็น JSON"
)
async def delete_customer_json(
    customer_id: int = Path(..., ge=1),
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    result = await _perform_delete_customer(session, customer_id)
    return result

# ---------- Utils ----------
async def _get_customer_or_404(session: AsyncSession, customer_id: int) -> Customer:
    cust = (
        (await session.execute(
            select(Customer)
            .options(selectinload(Customer.phones), selectinload(Customer.address))
            .where(Customer.id == customer_id)
        )).scalars().first()
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    return cust

def _to_customer_out(c: Customer) -> CustomerOut:
    addr = None
    if c.address:
        addr = AddressOut(
            id=c.address.id,
            line1=c.address.line1,
            line2=c.address.line2,
            subdistrict=c.address.subdistrict,
            district=c.address.district,
            province=c.address.province,
            postal_code=c.address.postal_code,
            country_code=c.address.country_code,
            latitude=dec_to_float(c.address.latitude),
            longitude=dec_to_float(c.address.longitude),
        )
    phones = [
        PhoneOut(
            id=p.id,
            phone_number=p.phone_number,
            phone_type=p.phone_type,
            is_primary=bool(p.is_primary),
        )
        for p in c.phones
    ]
    return CustomerOut(
        id=c.id,
        first_name=c.first_name,
        last_name=c.last_name,
        full_name=c.full_name,
        national_id=c.national_id,
        email=c.email,
        policy_number=c.policy_number,
        policy_type=c.policy_type,
        insurer_name=c.insurer_name,
        product_name=c.product_name,
        coverage_summary=c.coverage_summary,
        start_date=c.start_date,
        end_date=c.end_date,
        status=c.status,
        premium_amount=dec_to_float(c.premium_amount) or 0.0,
        currency=c.currency,
        address=addr,
        phones=phones,
    )

@app.patch(
    "/customers/{customer_id}",
    response_model=CustomerOut,
    tags=["Customers"],
    summary="อัปเดตข้อมูลลูกค้าแบบบางส่วน (Partial Update)"
)
async def patch_customer(
    customer_id: int = Path(..., ge=1),
    payload: CustomerUpdate = ...,
    session: AsyncSession = Depends(get_session),
    _apikey: str = Depends(require_api_key),
):
    cust = await _get_customer_or_404(session, customer_id)

    updates = payload.model_dump(exclude_unset=True)

    new_start = updates.get("start_date", cust.start_date)
    new_end = updates.get("end_date", cust.end_date)
    _validate_dates(new_start, new_end)

    try:
        if "policy_type" in updates and updates["policy_type"] is not None:
            cust.policy_type = normalize_policy_type(updates["policy_type"])

        if "policy_number" in updates and updates["policy_number"] is not None:
            new_pn = updates["policy_number"]
            if new_pn != cust.policy_number:
                exists = await session.scalar(
                    select(Customer.id).where(Customer.policy_number == new_pn)
                )
                if exists:
                    raise HTTPException(
                        status_code=409,
                        detail=f"policy_number '{new_pn}' already exists"
                    )
                cust.policy_number = new_pn

        if "premium_amount" in updates and updates["premium_amount"] is not None:
            cust.premium_amount = Decimal(str(updates["premium_amount"]))

        if "start_date" in updates and updates["start_date"] is not None:
            cust.start_date = updates["start_date"]
        if "end_date" in updates and updates["end_date"] is not None:
            cust.end_date = updates["end_date"]

        for fld in ["first_name","last_name","national_id","email","insurer_name",
                    "product_name","coverage_summary","status","currency"]:
            if fld in updates and updates[fld] is not None:
                val = updates[fld].strip() if isinstance(updates[fld], str) else updates[fld]
                setattr(cust, fld, val)

        if "address" in updates and updates["address"] is not None:
            addr_data: dict = updates["address"]
            addr = await session.get(Address, cust.address_id) if cust.address_id else None
            if addr is None:
                addr = Address()
                session.add(addr)
                await session.flush()
                cust.address_id = addr.id

            for f in ("line1","line2","subdistrict","district","province","postal_code","country_code"):
                if f in addr_data and addr_data[f] is not None:
                    setattr(addr, f, addr_data[f])
            if "latitude" in addr_data and addr_data["latitude"] is not None:
                addr.latitude = Decimal(str(addr_data["latitude"]))
            if "longitude" in addr_data and addr_data["longitude"] is not None:
                addr.longitude = Decimal(str(addr_data["longitude"]))

        if "phones" in updates and updates["phones"] is not None:
            phones_data: list = updates["phones"]
            phones_models = [PhoneIn(**ph) for ph in phones_data]
            _validate_phones_payload(phones_models)

            await session.execute(sqla_delete(Phone).where(Phone.customer_id == cust.id))
            for ph in phones_models:
                session.add(Phone(
                    customer_id=cust.id,
                    phone_number=ph.phone_number.strip(),
                    phone_type=norm_phone_type(ph.phone_type),
                    is_primary=bool(ph.is_primary),
                ))

        await session.commit()

    except IntegrityError as e:
        await session.rollback()
        msg = str(e.orig)
        if "policy_number" in msg or "uq_customer_policy_number" in msg:
            raise HTTPException(status_code=409, detail="policy_number already exists")
        raise HTTPException(status_code=409, detail=f"Integrity error: {msg}")

    cust = (
        (await session.execute(
            select(Customer)
            .options(selectinload(Customer.phones), selectinload(Customer.address))
            .where(Customer.id == cust.id)
        )).scalars().first()
    )
    return _to_customer_out(cust)
