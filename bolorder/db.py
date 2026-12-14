"""Database tables and a small repository used by tools, the graph and the dashboard.

Works with SQLite locally and Postgres (e.g. Neon) when DATABASE_URL points there.
"""

from __future__ import annotations

import csv
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Field, Session, SQLModel, create_engine, delete, select

ORDER_STATUSES = {"draft", "pending_approval", "confirmed", "rejected"}


class Product(SQLModel, table=True):
    sku: str = Field(primary_key=True)
    brand: str
    product: str
    variant: str = ""
    pack_size: float
    pack_unit: str
    case_qty: int
    strip_qty: int | None = None
    mrp: float
    rate: float
    gst_pct: float
    category: str
    aliases: str = ""

    @property
    def name(self) -> str:
        size = f"{self.pack_size:g}{self.pack_unit}"
        return f"{self.brand} {self.product} {size}"

    @property
    def alias_list(self) -> list[str]:
        return [a.strip() for a in self.aliases.split("|") if a.strip()]


class Retailer(SQLModel, table=True):
    retailer_id: str = Field(primary_key=True)
    shop_name: str
    owner_name: str
    telegram_user_id: str | None = Field(default=None, index=True)
    area: str
    language: str
    price_tier: str
    credit_limit: float
    outstanding: float
    usual_order_day: str


class Stock(SQLModel, table=True):
    sku: str = Field(primary_key=True)
    on_hand_units: int
    reserved_units: int = 0
    next_restock_date: str | None = None

    @property
    def available(self) -> int:
        return max(0, self.on_hand_units - self.reserved_units)


class Scheme(SQLModel, table=True):
    scheme_id: str = Field(primary_key=True)
    applies_to: str
    type: str
    params: str
    valid_from: str
    valid_to: str
    tiers: str

    @property
    def params_dict(self) -> dict:
        return json.loads(self.params)

    @property
    def tier_list(self) -> list[str]:
        return [t.strip() for t in self.tiers.split("|") if t.strip()]


class Order(SQLModel, table=True):
    order_id: str = Field(primary_key=True)
    retailer_id: str = Field(index=True)
    created_at: str
    status: str
    total: float = 0.0
    note: str = ""
    retailer_confirmed: bool = False     # set only when the retailer presses Confirm
    owner_decision: str | None = None    # "approved" | "rejected", set only by the owner


class OrderLine(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    order_id: str = Field(index=True)
    sku: str
    units: int
    unit_rate: float
    free_units: int = 0
    discount_pct: float = 0.0
    line_total: float


class Alias(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    alias_text: str = Field(index=True)
    sku: str
    retailer_id: str | None = None
    source: str = "owner_correction"
    created_at: str


class ConversationThread(SQLModel, table=True):
    """The LangGraph thread currently used for each retailer's conversation."""

    retailer_id: str = Field(primary_key=True)
    thread_id: str
    updated_at: str


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _blank_to_none(row: dict) -> dict:
    """Drop empty CSV cells so the model's defaults (None or "") apply."""
    return {k: v for k, v in row.items() if v != ""}


def is_postgres(url: str | None) -> bool:
    return bool(url) and "://" in url and url.split("://", 1)[0].split("+")[0] in (
        "postgres", "postgresql")


def sqlalchemy_url(url: str) -> str:
    """Neon and Heroku style postgres:// or postgresql:// -> postgresql+psycopg:// (psycopg 3,
    the driver this project installs). Other URLs are returned unchanged."""
    return "postgresql+psycopg://" + url.split("://", 1)[1] if is_postgres(url) else url


def libpq_url(url: str) -> str:
    """The same database as a plain postgresql:// URL, the form psycopg itself accepts."""
    return "postgresql://" + url.split("://", 1)[1] if is_postgres(url) else url


class Repo:
    def __init__(self, database_url: str = "sqlite:///bolorder.db") -> None:
        kwargs = {"connect_args": {"check_same_thread": False}} \
            if database_url.startswith("sqlite") else {}
        self.engine = create_engine(sqlalchemy_url(database_url), **kwargs)
        SQLModel.metadata.create_all(self.engine)

    def session(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    # ------------------------------------------------------------ loading
    def load_csv_dir(self, data_dir: str | Path) -> dict[str, int]:
        """Replace catalog, retailers, stock, schemes and order history with the CSVs."""
        data_dir = Path(data_dir)
        tables = [("products.csv", Product), ("retailers.csv", Retailer),
                  ("stock.csv", Stock), ("schemes.csv", Scheme), ("orders.csv", Order),
                  ("order_lines.csv", OrderLine)]
        counts = {}
        with self.session() as s:
            for _, model in reversed(tables):
                s.exec(delete(model))
            for name, model in tables:
                path = data_dir / name
                if not path.exists():
                    continue
                with open(path, newline="", encoding="utf-8") as f:
                    rows = [model.model_validate(_blank_to_none(r)) for r in csv.DictReader(f)]
                s.add_all(rows)
                counts[name] = len(rows)
            s.commit()
        return counts

    # ------------------------------------------------------------ reads
    def products(self) -> list[Product]:
        with self.session() as s:
            return list(s.exec(select(Product)))

    def product(self, sku: str) -> Product | None:
        with self.session() as s:
            return s.get(Product, sku)

    def retailer(self, retailer_id: str) -> Retailer | None:
        with self.session() as s:
            return s.get(Retailer, retailer_id)

    def retailer_by_telegram(self, user_id: str) -> Retailer | None:
        with self.session() as s:
            return s.exec(select(Retailer).where(Retailer.telegram_user_id == str(user_id))).first()

    def link_telegram(self, retailer_id: str, user_id: str) -> bool:
        with self.session() as s:
            r = s.get(Retailer, retailer_id)
            if r is None:
                return False
            for other in s.exec(select(Retailer).where(Retailer.telegram_user_id == str(user_id))):
                other.telegram_user_id = None
            r.telegram_user_id = str(user_id)
            s.add(r)
            s.commit()
            return True

    def stock(self, sku: str) -> Stock | None:
        with self.session() as s:
            return s.get(Stock, sku)

    def schemes(self) -> list[Scheme]:
        with self.session() as s:
            return list(s.exec(select(Scheme)))

    def aliases(self) -> list[Alias]:
        with self.session() as s:
            return list(s.exec(select(Alias)))

    def order(self, order_id: str) -> tuple[Order, list[OrderLine]] | None:
        with self.session() as s:
            o = s.get(Order, order_id)
            if o is None:
                return None
            lines = list(s.exec(select(OrderLine).where(OrderLine.order_id == order_id)))
            return o, lines

    def last_order(self, retailer_id: str) -> tuple[Order, list[OrderLine]] | None:
        with self.session() as s:
            o = s.exec(select(Order).where(Order.retailer_id == retailer_id,
                                           Order.status == "confirmed")
                       .order_by(Order.created_at.desc())).first()
        return self.order(o.order_id) if o else None

    def average_order_value(self, retailer_id: str) -> float | None:
        with self.session() as s:
            totals = [o.total for o in s.exec(select(Order).where(
                Order.retailer_id == retailer_id, Order.status == "confirmed"))]
        return sum(totals) / len(totals) if totals else None

    def purchased_skus(self, retailer_id: str) -> set[str]:
        with self.session() as s:
            ids = [o.order_id for o in s.exec(select(Order).where(
                Order.retailer_id == retailer_id, Order.status == "confirmed"))]
            if not ids:
                return set()
            return {line.sku for line in s.exec(select(OrderLine).where(
                OrderLine.order_id.in_(ids)))}

    def orders(self, status: str | None = None, limit: int = 100) -> list[Order]:
        with self.session() as s:
            q = select(Order)
            if status:
                q = q.where(Order.status == status)
            return list(s.exec(q.order_by(Order.created_at.desc()).limit(limit)))

    # ------------------------------------------------------------ writes
    def create_order(self, retailer_id: str, lines: list[dict], status: str = "draft",
                     note: str = "") -> str:
        if status not in ORDER_STATUSES:
            raise ValueError(f"unknown status {status!r}")
        order_id = f"O-{uuid.uuid4().hex[:8].upper()}"
        total = round(sum(float(line["line_total"]) for line in lines), 2)
        with self.session() as s:
            s.add(Order(order_id=order_id, retailer_id=retailer_id, created_at=_now(),
                        status=status, total=total, note=note))
            for line in lines:
                s.add(OrderLine(order_id=order_id, sku=line["sku"], units=int(line["units"]),
                                unit_rate=float(line["unit_rate"]),
                                free_units=int(line.get("free_units", 0)),
                                discount_pct=float(line.get("discount_pct", 0.0)),
                                line_total=float(line["line_total"])))
            s.commit()
        return order_id

    def set_order_status(self, order_id: str, status: str) -> None:
        if status not in ORDER_STATUSES:
            raise ValueError(f"unknown status {status!r}")
        with self.session() as s:
            o = s.get(Order, order_id)
            if o is None:
                raise KeyError(order_id)
            o.status = status
            s.add(o)
            s.commit()

    def reserve_stock(self, lines: list[dict]) -> None:
        with self.session() as s:
            for line in lines:
                st = s.get(Stock, line["sku"])
                if st is not None:
                    st.reserved_units += int(line["units"]) + int(line.get("free_units", 0))
                    s.add(st)
            s.commit()

    def add_outstanding(self, retailer_id: str, amount: float) -> None:
        with self.session() as s:
            r = s.get(Retailer, retailer_id)
            r.outstanding = round(r.outstanding + amount, 2)
            s.add(r)
            s.commit()

    def record_retailer_confirmation(self, order_id: str) -> None:
        """Called only from the retailer's Confirm button, never from an LLM tool."""
        with self.session() as s:
            o = s.get(Order, order_id)
            o.retailer_confirmed = True
            s.add(o)
            s.commit()

    def record_owner_decision(self, order_id: str, decision: str) -> None:
        """Called only from the owner's chat or dashboard, never from an LLM tool."""
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be 'approved' or 'rejected'")
        with self.session() as s:
            o = s.get(Order, order_id)
            o.owner_decision = decision
            if decision == "rejected":
                o.status = "rejected"
            s.add(o)
            s.commit()

    def replace_order_lines(self, order_id: str, lines: list[dict]) -> None:
        with self.session() as s:
            s.exec(delete(OrderLine).where(OrderLine.order_id == order_id))
            for line in lines:
                s.add(OrderLine(order_id=order_id, sku=line["sku"], units=int(line["units"]),
                                unit_rate=float(line["unit_rate"]),
                                free_units=int(line.get("free_units", 0)),
                                discount_pct=float(line.get("discount_pct", 0.0)),
                                line_total=float(line["line_total"])))
            o = s.get(Order, order_id)
            o.total = round(sum(float(x["line_total"]) for x in lines), 2)
            s.add(o)
            s.commit()

    def thread_for(self, retailer_id: str) -> str | None:
        with self.session() as s:
            row = s.get(ConversationThread, retailer_id)
            return row.thread_id if row else None

    def set_thread(self, retailer_id: str, thread_id: str) -> None:
        with self.session() as s:
            row = s.get(ConversationThread, retailer_id) or ConversationThread(
                retailer_id=retailer_id, thread_id=thread_id, updated_at=_now())
            row.thread_id, row.updated_at = thread_id, _now()
            s.add(row)
            s.commit()

    def add_alias(self, alias_text: str, sku: str, retailer_id: str | None = None,
                  source: str = "owner_correction") -> None:
        with self.session() as s:
            s.add(Alias(alias_text=alias_text.strip().lower(), sku=sku, retailer_id=retailer_id,
                        source=source, created_at=_now()))
            s.commit()
