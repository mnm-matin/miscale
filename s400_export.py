import asyncio
import json
import struct
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from bleak import BleakScanner
from cryptography.hazmat.primitives.ciphers.aead import AESCCM
from cryptography.exceptions import InvalidTag

from s400_body_composition import UserProfile, compute_s400_body_composition


SCALE_MAC = ""  # Option A: set here (or use private/s400_secrets.py)
BINDKEY_HEX = ""  # Option A: set here (or use private/s400_secrets.py)
PROFILE_ID_FILTER = None  # e.g. 1 to only accept one profile ID

# Optional: set these to compute body composition metrics (fat%, water%, etc.)
# Best practice: keep them in a gitignored file `private/s400_profile.py`.
USER_SEX: str | None = None  # "male" or "female"
USER_AGE_YEARS: int | None = None
USER_HEIGHT_CM: int | None = None

SCAN_TIMEOUT_SECONDS = 300.0

MIBEACON_SERVICE_UUID = "0000fe95-0000-1000-8000-00805f9b34fb"  # Xiaomi MiBeacon
OBJ_S400 = 0x6E16

_PRIVATE_DIR = Path(__file__).resolve().parent / "private"
_LATEST_JSON_PATH = _PRIVATE_DIR / "s400_latest.json"
_MEASUREMENTS_NDJSON_PATH = _PRIVATE_DIR / "s400_measurements.ndjson"
_RAW_FRAMES_LOG_PATH = _PRIVATE_DIR / "s400_frames.log"


_SCALE_MAC: str | None = None
_BINDKEY_HEX: str | None = None
try:
    from private.s400_secrets import BINDKEY_HEX as _BINDKEY_HEX
    from private.s400_secrets import SCALE_MAC as _SCALE_MAC
except ImportError:
    pass


_USER_SEX: str | None = None
_USER_AGE_YEARS: int | None = None
_USER_HEIGHT_CM: int | None = None
try:
    from private.s400_profile import USER_AGE_YEARS as _USER_AGE_YEARS
    from private.s400_profile import USER_HEIGHT_CM as _USER_HEIGHT_CM
    from private.s400_profile import USER_SEX as _USER_SEX
except ImportError:
    pass


@dataclass
class S400Measurement:
    mac: str
    profile_id: int | None = None
    weight_kg: float | None = None
    impedance_ohm: float | None = None
    impedance_low_ohm: float | None = None
    heart_rate_bpm: int | None = None
    device_timestamp: int | None = None

    body_composition: dict | None = None
    app_fat_percent: float | None = None

    first_seen_unix: int | None = None
    last_seen_unix: int | None = None

    def apply_partial(self, partial: dict) -> None:
        if self.profile_id is None and "profile_id" in partial:
            self.profile_id = partial["profile_id"]
        if "weight_kg" in partial:
            self.weight_kg = partial["weight_kg"]
        if "impedance_ohm" in partial:
            self.impedance_ohm = partial["impedance_ohm"]
        if "impedance_low_ohm" in partial:
            self.impedance_low_ohm = partial["impedance_low_ohm"]
        if "heart_rate_bpm" in partial:
            self.heart_rate_bpm = partial["heart_rate_bpm"]
        if "device_timestamp" in partial:
            self.device_timestamp = partial["device_timestamp"]

        now = int(time.time())
        if self.first_seen_unix is None:
            self.first_seen_unix = now
        self.last_seen_unix = now

    def is_complete(self) -> bool:
        return self.weight_kg is not None and (
            self.impedance_ohm is not None or self.impedance_low_ohm is not None
        )

    def to_json(self) -> str:
        out = {
            "mac": self.mac,
            "profile_id": self.profile_id,
            "weight_kg": self.weight_kg,
            "impedance_ohm": self.impedance_ohm,
            "impedance_low_ohm": self.impedance_low_ohm,
            "heart_rate_bpm": self.heart_rate_bpm,
            "device_timestamp": self.device_timestamp,
            "received_first_unix": self.first_seen_unix,
            "received_last_unix": self.last_seen_unix,
        }

        if self.body_composition:
            out.update(self.body_composition)

        if self.app_fat_percent is not None:
            out["app_fat_percent"] = self.app_fat_percent

        return json.dumps(out, separators=(",", ":"), sort_keys=True)


def _mac_to_bytes(mac: str) -> bytes:
    return bytes.fromhex(mac.replace(":", "").replace("-", ""))


def _source_mac_bytes(source_id: str) -> bytes | None:
    if ":" in source_id or "-" in source_id:
        return _mac_to_bytes(source_id)
    return None


def _mibeacon_service_data(service_data: dict[str, bytes]) -> bytes | None:
    for uuid, data in service_data.items():
        u = uuid.lower()
        if u.startswith("0x"):
            u = u[2:]
        if u == MIBEACON_SERVICE_UUID or u in {"fe95", "0000fe95"}:
            return data
    return None


def _decrypt_mibeacon_v4_v5(aesccm: AESCCM, payload: bytes, xiaomi_mac: bytes, start: int) -> bytes:
    nonce = b"".join([xiaomi_mac[::-1], payload[2:5], payload[-7:-4]])
    associated_data = b"\x11"
    mic = payload[-4:]
    encrypted_payload = payload[start:-7]
    return aesccm.decrypt(nonce, encrypted_payload + mic, associated_data)


def _xiaomi_mac_from_frame(payload: bytes) -> bytes | None:
    if len(payload) < 11:
        return None
    frctrl = payload[0] + (payload[1] << 8)
    frctrl_mac_include = (frctrl >> 4) & 1
    if frctrl_mac_include == 0:
        return None
    return payload[5:11][::-1]


def _mibeacon_payload(aesccm: AESCCM, payload: bytes, source_mac: bytes | None) -> bytes:
    i = 5
    if len(payload) < i:
        return b""

    frctrl = payload[0] + (payload[1] << 8)
    frctrl_object_include = (frctrl >> 6) & 1
    frctrl_capability_include = (frctrl >> 5) & 1
    frctrl_mac_include = (frctrl >> 4) & 1
    frctrl_is_encrypted = (frctrl >> 3) & 1
    frctrl_version = frctrl >> 12

    if frctrl_mac_include != 0:
        if len(payload) < i + 6:
            return b""
        xiaomi_mac = payload[5:11][::-1]
        i += 6
    else:
        if source_mac is None:
            return b""
        xiaomi_mac = source_mac

    if frctrl_capability_include != 0:
        if len(payload) < i + 1:
            return b""
        i += 1
        capability_types = payload[i - 1]
        if (capability_types & 0x20) != 0:
            if len(payload) < i + 1:
                return b""
            i += 1

    if frctrl_object_include == 0:
        return b""

    if frctrl_is_encrypted == 0:
        return payload[i:]

    if frctrl_version <= 3:
        raise NotImplementedError("MiBeacon legacy encryption (v2/v3) not supported")

    if len(payload) < i + 9:
        return b""

    return _decrypt_mibeacon_v4_v5(aesccm, payload, xiaomi_mac, i)


def _iter_objects(mibeacon_payload: bytes):
    idx = 0
    while idx + 3 <= len(mibeacon_payload):
        obj_id = int.from_bytes(mibeacon_payload[idx : idx + 2], "little")
        obj_len = mibeacon_payload[idx + 2]
        start = idx + 3
        end = start + obj_len
        if end > len(mibeacon_payload):
            return
        yield obj_id, mibeacon_payload[start:end]
        idx = end


def _parse_s400_obj(xobj: bytes) -> dict:
    if len(xobj) != 9:
        return {}

    profile_id, data, device_ts = struct.unpack("<BII", xobj)
    if data == 0:
        return {}

    mass = data & 0x7FF
    heart_rate_raw = (data >> 11) & 0x7F
    impedance = data >> 18

    out: dict = {"profile_id": profile_id, "device_timestamp": device_ts}

    if mass != 0:
        out["weight_kg"] = mass / 10

    if 0 < heart_rate_raw < 127:
        out["heart_rate_bpm"] = heart_rate_raw + 50

    if impedance != 0:
        if mass != 0:
            out["impedance_ohm"] = impedance / 10
        else:
            out["impedance_low_ohm"] = impedance / 10

    return out


def decode_s400_measurement(service_data: bytes, source_mac: str, aesccm: AESCCM) -> list[dict]:
    source_mac_bytes = _source_mac_bytes(source_mac)
    mibeacon_payload = _mibeacon_payload(aesccm, service_data, source_mac_bytes)

    out: list[dict] = []
    for obj_id, obj_payload in _iter_objects(mibeacon_payload):
        if obj_id != OBJ_S400:
            continue
        decoded = _parse_s400_obj(obj_payload)
        if decoded:
            out.append(decoded)
    return out


async def main() -> None:
    scale_mac = _SCALE_MAC or SCALE_MAC
    bindkey_hex = _BINDKEY_HEX or BINDKEY_HEX

    if not scale_mac or not bindkey_hex:
        print("Configure SCALE_MAC and BINDKEY_HEX in private/s400_secrets.py before scanning.", file=sys.stderr)
        return

    user_sex = _USER_SEX or USER_SEX
    user_age_years = _USER_AGE_YEARS or USER_AGE_YEARS
    user_height_cm = _USER_HEIGHT_CM or USER_HEIGHT_CM

    user_profile: UserProfile | None = None
    if user_sex is not None and user_age_years is not None and user_height_cm is not None:
        try:
            sex_norm = str(user_sex).strip().lower()
            if sex_norm not in {"male", "female"}:
                raise ValueError("USER_SEX must be 'male' or 'female'")
            user_profile = UserProfile(
                sex=sex_norm,
                age_years=int(user_age_years),
                height_cm=int(user_height_cm),
            )
        except Exception as exc:
            print(f"Invalid user profile config; skipping body composition ({exc})", file=sys.stderr)

    bindkey = bytes.fromhex(bindkey_hex)
    aesccm = AESCCM(bindkey, tag_length=4)

    scale_mac_bytes = _mac_to_bytes(scale_mac)

    stop_event = asyncio.Event()
    measurement = S400Measurement(mac=scale_mac.upper())
    saw_scale = False
    saw_invalid_tag = False

    print(
        f"Listening for S400 {scale_mac.upper()} (timeout {SCAN_TIMEOUT_SECONDS:.0f}s)...",
        file=sys.stderr,
    )

    def callback(device, advertising_data):
        nonlocal saw_scale
        nonlocal saw_invalid_tag
        service_data = _mibeacon_service_data(advertising_data.service_data)
        if service_data is None:
            return

        xiaomi_mac = _xiaomi_mac_from_frame(service_data)
        if xiaomi_mac is not None and xiaomi_mac != scale_mac_bytes:
            return

        # If this looks like a "data" frame (object included / encrypted / longer than idle beacon),
        # persist the raw bytes so we can decode offline even if parsing fails.
        if xiaomi_mac is not None and xiaomi_mac == scale_mac_bytes and len(service_data) >= 2:
            frctrl = service_data[0] + (service_data[1] << 8)
            frctrl_object_include = (frctrl >> 6) & 1
            frctrl_is_encrypted = (frctrl >> 3) & 1
            if frctrl_object_include != 0 or frctrl_is_encrypted != 0 or len(service_data) != 11:
                try:
                    _PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
                    _RAW_FRAMES_LOG_PATH.open("a", encoding="utf-8").write(
                        f"{int(time.time())} dev={device.address} len={len(service_data)} frctrl=0x{frctrl:04x} hex={service_data.hex()}\n"
                    )
                except OSError:
                    pass

        if not saw_scale and xiaomi_mac is not None and xiaomi_mac == scale_mac_bytes:
            frctrl = service_data[0] + (service_data[1] << 8) if len(service_data) >= 2 else None
            version = (frctrl >> 12) if frctrl is not None else None
            is_encrypted = ((frctrl >> 3) & 1) if frctrl is not None else None
            obj_included = ((frctrl >> 6) & 1) if frctrl is not None else None
            saw_scale = True
            print(
                f"Saw scale MiBeacon advertisements from device id {device.address} "
                f"(len={len(service_data)} v={version} enc={is_encrypted} obj={obj_included})",
                file=sys.stderr,
            )

        # On macOS, Bleak often exposes a UUID instead of a real BLE MAC.
        # If the MiBeacon frame doesn't include the MAC, decrypt using the configured SCALE_MAC.
        decode_source = device.address if xiaomi_mac is not None else scale_mac

        try:
            decoded_objects = decode_s400_measurement(service_data, decode_source, aesccm)
        except InvalidTag:
            if not saw_invalid_tag:
                saw_invalid_tag = True
                print(
                    "Got an encrypted scale frame but AES-CCM tag verification failed (InvalidTag). "
                    "This usually means SCALE_MAC or BINDKEY_HEX is wrong.",
                    file=sys.stderr,
                )
            return

        if not decoded_objects:
            return

        if not saw_scale:
            saw_scale = True
            print(f"Saw scale advertisements from device id {device.address}", file=sys.stderr)

        for partial in decoded_objects:
            if PROFILE_ID_FILTER is not None and partial["profile_id"] != PROFILE_ID_FILTER:
                continue
            measurement.apply_partial(partial)
            print(f"Partial: {partial}", file=sys.stderr)

        if measurement.is_complete():
            stop_event.set()

    try:
        async with BleakScanner(callback):
            await asyncio.wait_for(stop_event.wait(), timeout=SCAN_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        print("Timed out waiting for a complete measurement.", file=sys.stderr)
        return

    if user_profile is not None and measurement.weight_kg is not None:
        impedance = measurement.impedance_ohm
        if impedance is None:
            impedance = measurement.impedance_low_ohm

        if impedance is not None:
            try:
                measurement.body_composition = compute_s400_body_composition(
                    weight_kg=measurement.weight_kg,
                    impedance_ohm=impedance,
                    profile=user_profile,
                )
            except Exception as exc:
                print(f"Failed to compute body composition; continuing without it ({exc})", file=sys.stderr)

    # Optional: let the user enter the Xiaomi Home/app-reported body fat percent.
    # Keep stdout clean (JSON-only) by printing prompts to stderr.
    if sys.stdin.isatty():
        computed_fat = None
        if measurement.body_composition and "fat_percent" in measurement.body_composition:
            computed_fat = measurement.body_composition["fat_percent"]

        try:
            if computed_fat is not None:
                prompt = (
                    f"Optional: enter Xiaomi Home body fat % (computed fat%={computed_fat}) "
                    "or press Enter to skip: "
                )
            else:
                prompt = "Optional: enter Xiaomi Home body fat % or press Enter to skip: "

            print(prompt, file=sys.stderr, end="", flush=True)
            raw = sys.stdin.readline()
        except Exception:
            raw = ""

        s = (raw or "").strip()
        if s:
            s = s.replace("%", "").strip().replace(",", ".")
            try:
                value = float(s)
                if 0 <= value <= 100:
                    measurement.app_fat_percent = round(value, 1)
                else:
                    print("Invalid app fat% (out of range); skipping.", file=sys.stderr)
            except ValueError:
                print("Invalid app fat% (not a number); skipping.", file=sys.stderr)

    json_line = measurement.to_json()
    print(json_line)

    try:
        _PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
        _LATEST_JSON_PATH.write_text(json_line + "\n", encoding="utf-8")
        _MEASUREMENTS_NDJSON_PATH.open("a", encoding="utf-8").write(json_line + "\n")
        print(
            f"Wrote JSON to {_LATEST_JSON_PATH} and appended to {_MEASUREMENTS_NDJSON_PATH}",
            file=sys.stderr,
        )
    except OSError:
        pass

    from s400_sync import push_measurement

    result = push_measurement(measurement)
    if result:
        print(f"Synced to server (id={result.get('id', 'ok')})", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(main())
