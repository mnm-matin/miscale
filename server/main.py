"""FastAPI server for Mi Scale S400 measurements."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt
from pydantic import BaseModel

from .database import (
    Device,
    Measurement,
    User,
    get_device_by_api_key,
    get_session,
    get_user_by_email,
    hash_password,
    verify_password,
)

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be set before starting the server")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24 * 7  # 1 week
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",")
    if origin.strip()
]

app = FastAPI(title="Mi Scale S400 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Schemas ---


class BodyCompositionIn(BaseModel):
    bmi: float | None = None
    fat_percent: float | None = None
    water_percent: float | None = None
    muscle_mass_kg: float | None = None
    bone_mass_kg: float | None = None
    protein_percent: float | None = None
    visceral_fat: float | None = None
    metabolic_age_years: int | None = None
    bmr_kcal_day: int | None = None
    ideal_weight_kg: float | None = None
    body_type: int | None = None
    body_type_name: str | None = None


class UserProfileIn(BaseModel):
    sex: str | None = None
    age_years: int | None = None
    height_cm: int | None = None


class MeasurementCreate(BaseModel):
    scale_mac: str
    profile_id: int | None = None
    weight_kg: float
    impedance_ohm: float | None = None
    impedance_low_ohm: float | None = None
    heart_rate_bpm: int | None = None
    device_timestamp: int | None = None
    timestamp: int  # Unix timestamp from client
    body_composition: BodyCompositionIn | None = None
    user_profile: UserProfileIn | None = None


class MeasurementOut(BaseModel):
    id: int
    scale_mac: str
    profile_id: int | None
    weight_kg: float
    impedance_ohm: float | None
    impedance_low_ohm: float | None
    heart_rate_bpm: int | None
    bmi: float | None
    fat_percent: float | None
    water_percent: float | None
    muscle_mass_kg: float | None
    bone_mass_kg: float | None
    protein_percent: float | None
    visceral_fat: float | None
    metabolic_age_years: int | None
    bmr_kcal_day: int | None
    ideal_weight_kg: float | None
    body_type: int | None
    body_type_name: str | None
    user_sex: str | None
    user_age_years: int | None
    user_height_cm: int | None
    timestamp: int
    created_at: datetime

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# --- Auth helpers ---


def create_access_token(user_id: int) -> str:
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    return jwt.encode({"sub": str(user_id), "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(authorization: Annotated[str | None, Header()] = None) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid authorization header")

    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", 0))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")

    session = get_session()
    user = session.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def get_device_from_api_key(x_api_key: Annotated[str | None, Header()] = None) -> Device:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")

    device = get_device_by_api_key(x_api_key)
    if not device:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return device


# --- Routes ---


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/auth/login", response_model=TokenResponse)
async def login(data: LoginRequest):
    user = get_user_by_email(data.email)
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    return TokenResponse(access_token=create_access_token(user.id))


@app.post("/api/measurements", response_model=MeasurementOut, status_code=201)
async def create_measurement(data: MeasurementCreate, device: Device = Depends(get_device_from_api_key)):
    session = get_session()

    measurement = Measurement(
        device_id=device.id,
        scale_mac=data.scale_mac,
        profile_id=data.profile_id,
        weight_kg=data.weight_kg,
        impedance_ohm=data.impedance_ohm,
        impedance_low_ohm=data.impedance_low_ohm,
        heart_rate_bpm=data.heart_rate_bpm,
        device_timestamp=data.device_timestamp,
        timestamp=data.timestamp,
    )

    if data.body_composition:
        bc = data.body_composition
        measurement.bmi = bc.bmi
        measurement.fat_percent = bc.fat_percent
        measurement.water_percent = bc.water_percent
        measurement.muscle_mass_kg = bc.muscle_mass_kg
        measurement.bone_mass_kg = bc.bone_mass_kg
        measurement.protein_percent = bc.protein_percent
        measurement.visceral_fat = bc.visceral_fat
        measurement.metabolic_age_years = bc.metabolic_age_years
        measurement.bmr_kcal_day = bc.bmr_kcal_day
        measurement.ideal_weight_kg = bc.ideal_weight_kg
        measurement.body_type = bc.body_type
        measurement.body_type_name = bc.body_type_name

    if data.user_profile:
        up = data.user_profile
        measurement.user_sex = up.sex
        measurement.user_age_years = up.age_years
        measurement.user_height_cm = up.height_cm

    session.add(measurement)
    session.commit()
    session.refresh(measurement)

    return measurement


@app.get("/api/measurements", response_model=list[MeasurementOut])
async def list_measurements(
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
):
    session = get_session()
    # Get all device IDs for this user
    device_ids = [d.id for d in session.query(Device).filter(Device.user_id == user.id).all()]

    measurements = (
        session.query(Measurement)
        .filter(Measurement.device_id.in_(device_ids))
        .order_by(Measurement.timestamp.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return measurements


@app.get("/api/measurements/latest", response_model=MeasurementOut | None)
async def get_latest_measurement(user: User = Depends(get_current_user)):
    session = get_session()
    device_ids = [d.id for d in session.query(Device).filter(Device.user_id == user.id).all()]

    measurement = (
        session.query(Measurement)
        .filter(Measurement.device_id.in_(device_ids))
        .order_by(Measurement.timestamp.desc())
        .first()
    )
    return measurement


# Mount static files for dashboard (must be last)
WEB_DIR = Path(os.environ.get("WEB_DIR", Path(__file__).resolve().parent.parent / "web"))
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="static")
