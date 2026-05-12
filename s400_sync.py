"""Push measurements to the central server."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from s400_export import S400Measurement

_PRIVATE_DIR = Path(__file__).resolve().parent / "private"
_CONFIG_PATH = _PRIVATE_DIR / "s400_server.json"


def load_server_config() -> dict | None:
    """Load server configuration from private/s400_server.json."""
    if not _CONFIG_PATH.exists():
        return None
    try:
        return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def measurement_to_payload(measurement: "S400Measurement") -> dict:
    payload: dict = {
        "scale_mac": measurement.mac,
        "profile_id": measurement.profile_id,
        "weight_kg": measurement.weight_kg,
        "impedance_ohm": measurement.impedance_ohm,
        "impedance_low_ohm": measurement.impedance_low_ohm,
        "heart_rate_bpm": measurement.heart_rate_bpm,
        "device_timestamp": measurement.device_timestamp,
        "timestamp": measurement.last_seen_unix or measurement.first_seen_unix,
    }

    body_composition = measurement.body_composition
    if body_composition:
        payload["body_composition"] = body_composition

        user_profile = {
            "sex": body_composition.get("user_sex"),
            "age_years": body_composition.get("user_age_years"),
            "height_cm": body_composition.get("user_height_cm"),
        }
        if all(value is not None for value in user_profile.values()):
            payload["user_profile"] = user_profile

    return payload


def push_measurement(measurement: "S400Measurement") -> dict | None:
    """
    Push a measurement to the server.

    Returns the server response on success, None on failure.
    Requires private/s400_server.json with:
    {
        "server_url": "https://your-domain.com",
        "api_key": "msk_..."
    }
    """
    config = load_server_config()
    if not config:
        return None

    server_url = config.get("server_url", "").rstrip("/")
    api_key = config.get("api_key", "")

    if not server_url or not api_key:
        return None

    payload = measurement_to_payload(measurement)

    # Import httpx here to make it optional
    try:
        import httpx
    except ImportError:
        print("httpx not installed, skipping server sync", file=sys.stderr)
        return None

    try:
        response = httpx.post(
            f"{server_url}/api/measurements",
            json=payload,
            headers={"X-API-Key": api_key},
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as e:
        print(f"Server returned error {e.response.status_code}: {e.response.text}", file=sys.stderr)
        return None
    except httpx.RequestError as e:
        print(f"Failed to connect to server: {e}", file=sys.stderr)
        return None
