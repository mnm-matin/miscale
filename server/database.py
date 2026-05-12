"""SQLite database models and helpers."""

from __future__ import annotations

import secrets
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from passlib.context import CryptContext
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATABASE_URL = f"sqlite:///{DATA_DIR / 'miscale.db'}"

Base = declarative_base()
PASSWORD_CONTEXT = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    devices = relationship("Device", back_populates="user")


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    api_key = Column(String, unique=True, nullable=False)
    name = Column(String)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="devices")
    measurements = relationship("Measurement", back_populates="device")


class Measurement(Base):
    __tablename__ = "measurements"

    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("devices.id"))
    scale_mac = Column(String, nullable=False)
    profile_id = Column(Integer)
    weight_kg = Column(Float, nullable=False)
    impedance_ohm = Column(Float)
    impedance_low_ohm = Column(Float)
    heart_rate_bpm = Column(Integer)

    # Body composition
    bmi = Column(Float)
    fat_percent = Column(Float)
    water_percent = Column(Float)
    muscle_mass_kg = Column(Float)
    bone_mass_kg = Column(Float)
    protein_percent = Column(Float)
    visceral_fat = Column(Float)
    metabolic_age_years = Column(Integer)
    bmr_kcal_day = Column(Integer)
    ideal_weight_kg = Column(Float)
    body_type = Column(Integer)
    body_type_name = Column(String)

    # User profile at measurement time
    user_sex = Column(String)
    user_age_years = Column(Integer)
    user_height_cm = Column(Integer)

    timestamp = Column(Integer, nullable=False)  # Unix timestamp from client
    device_timestamp = Column(Integer)  # Scale's internal timestamp
    created_at = Column(DateTime, default=datetime.utcnow)

    device = relationship("Device", back_populates="measurements")


_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
        Base.metadata.create_all(_engine)
    return _engine


def get_session() -> Session:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine())
    return _SessionLocal()


def hash_password(password: str) -> str:
    return PASSWORD_CONTEXT.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return PASSWORD_CONTEXT.verify(password, hashed)


def create_user(email: str, password: str) -> User:
    session = get_session()
    user = User(email=email, password_hash=hash_password(password))
    session.add(user)
    session.commit()
    session.refresh(user)
    print(f"Created user: {user.id} ({email})")
    return user


def create_device(user_id: int, name: str) -> str:
    session = get_session()
    api_key = f"msk_{secrets.token_hex(24)}"
    device = Device(user_id=user_id, api_key=api_key, name=name)
    session.add(device)
    session.commit()
    print(f"Created device: {device.id} ({name}) for user {user_id}")
    print(f"API Key: {api_key}")
    return api_key


def get_device_by_api_key(api_key: str) -> Device | None:
    session = get_session()
    return session.query(Device).filter(Device.api_key == api_key, Device.is_active.is_(True)).first()


def get_user_by_email(email: str) -> User | None:
    session = get_session()
    return session.query(User).filter(User.email == email).first()
