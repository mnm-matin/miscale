import argparse
import asyncio
import sys
import time

from bleak import BleakScanner
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from s400_export import (
    OBJ_S400,
    _iter_objects,
    _mac_to_bytes,
    _mibeacon_payload,
    _mibeacon_service_data,
    _parse_s400_obj,
    _xiaomi_mac_from_frame,
)


def _bytes_to_mac(mac_bytes: bytes) -> str:
    return ":".join(f"{b:02X}" for b in mac_bytes)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=(
            "Monitor Xiaomi MiBeacon (0xFE95) advertisements and report whether the S400 scale is "
            "broadcasting frames (and whether they decrypt with your bindkey)."
        )
    )
    p.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="Stop after this many seconds (default: 60). Use 0 for no timeout.",
    )
    p.add_argument(
        "--continuous",
        action="store_true",
        help="Do not stop early after the first matching/decrypted frame.",
    )
    p.add_argument(
        "--verbose",
        action="store_true",
        help="Print all MiBeacon frames (not only those matching the configured SCALE_MAC).",
    )
    p.add_argument(
        "--dump-hex",
        action="store_true",
        help="Include the raw MiBeacon service data as hex.",
    )
    p.add_argument(
        "--scale-mac",
        default=None,
        help="Override SCALE_MAC (format XX:XX:XX:XX:XX:XX). Defaults to private/s400_secrets.py if present.",
    )
    p.add_argument(
        "--bindkey-hex",
        default=None,
        help="Override BINDKEY_HEX (32 hex chars). Defaults to private/s400_secrets.py if present.",
    )
    return p.parse_args()


async def main() -> None:
    args = _parse_args()

    try:
        from private.s400_secrets import BINDKEY_HEX as _BINDKEY_HEX
        from private.s400_secrets import SCALE_MAC as _SCALE_MAC
    except ImportError:
        from s400_export import BINDKEY_HEX as _BINDKEY_HEX
        from s400_export import SCALE_MAC as _SCALE_MAC

    scale_mac = (args.scale_mac or _SCALE_MAC).upper()
    bindkey_hex = (args.bindkey_hex or _BINDKEY_HEX).lower()

    if not scale_mac or not bindkey_hex:
        print("Configure SCALE_MAC and BINDKEY_HEX in private/s400_secrets.py before monitoring.", file=sys.stderr)
        return

    scale_mac_bytes = _mac_to_bytes(scale_mac)
    aesccm = AESCCM(bytes.fromhex(bindkey_hex), tag_length=4)

    stop_event = asyncio.Event()

    stats = {
        "adv_total": 0,
        "mibeacon_total": 0,
        "embedded_mac_total": 0,
        "scale_mac_embedded": 0,
        "decrypt_ok": 0,
        "decrypt_invalid_tag": 0,
        "decrypt_other_error": 0,
        "s400_objects": 0,
    }

    print(
        (
            f"Monitoring MiBeacon (0xFE95) for SCALE_MAC={scale_mac} (timeout {args.timeout}s).\n"
            "Tip: the scale typically broadcasts useful frames only during/after weighing and often only when Xiaomi Home is fully killed."
        ),
        file=sys.stderr,
    )

    def callback(device, advertising_data) -> None:
        stats["adv_total"] += 1

        service_data = _mibeacon_service_data(advertising_data.service_data)
        if service_data is None:
            return

        stats["mibeacon_total"] += 1

        frctrl = None
        version = None
        is_encrypted = None
        mac_included = None
        obj_included = None
        if len(service_data) >= 2:
            frctrl = service_data[0] + (service_data[1] << 8)
            version = frctrl >> 12
            is_encrypted = (frctrl >> 3) & 1
            mac_included = (frctrl >> 4) & 1
            obj_included = (frctrl >> 6) & 1

        embedded_mac_bytes = _xiaomi_mac_from_frame(service_data)
        embedded_mac = _bytes_to_mac(embedded_mac_bytes) if embedded_mac_bytes else None
        if embedded_mac_bytes is not None:
            stats["embedded_mac_total"] += 1

        is_scale_by_embedded_mac = embedded_mac_bytes == scale_mac_bytes if embedded_mac_bytes else False
        if is_scale_by_embedded_mac:
            stats["scale_mac_embedded"] += 1

        decrypt_status = "n/a"
        object_ids: list[str] = []
        s400_partials: list[dict] = []
        try:
            # Always provide configured SCALE_MAC bytes as a fallback for frames without embedded MAC.
            mibeacon_payload = _mibeacon_payload(aesccm, service_data, scale_mac_bytes)
            if mibeacon_payload:
                decrypt_status = "ok"
                stats["decrypt_ok"] += 1
                for obj_id, obj_payload in _iter_objects(mibeacon_payload):
                    object_ids.append(f"0x{obj_id:04X}")
                    if obj_id == OBJ_S400:
                        decoded = _parse_s400_obj(obj_payload)
                        if decoded:
                            stats["s400_objects"] += 1
                            s400_partials.append(decoded)
            else:
                decrypt_status = "empty"
        except InvalidTag:
            decrypt_status = "invalid_tag"
            stats["decrypt_invalid_tag"] += 1
        except Exception:
            decrypt_status = "error"
            stats["decrypt_other_error"] += 1

        is_relevant = is_scale_by_embedded_mac or bool(s400_partials)
        if not args.verbose and not is_relevant:
            return

        ts = time.strftime("%H:%M:%S")
        rssi = getattr(device, "rssi", None)
        header = (
            f"[{ts}] dev={device.address} rssi={rssi} "
            f"embedded_mac={embedded_mac or '-'} scale_match={is_scale_by_embedded_mac} "
            f"len={len(service_data)} v={version} enc={is_encrypted} mac_inc={mac_included} obj_inc={obj_included} "
            f"decrypt={decrypt_status} objs={','.join(object_ids) if object_ids else '-'}"
        )

        print(header)
        if args.dump_hex:
            print(f"  hex={service_data.hex()}")
        for partial in s400_partials:
            print(f"  S400={partial}")

        if is_relevant and not args.continuous:
            stop_event.set()

    async def run_scan() -> None:
        async with BleakScanner(callback):
            await stop_event.wait()

    try:
        if args.timeout and args.timeout > 0:
            await asyncio.wait_for(run_scan(), timeout=args.timeout)
        else:
            await run_scan()
    except asyncio.TimeoutError:
        pass

    print(
        (
            "\nSummary:\n"
            f"  advertisements_seen={stats['adv_total']}\n"
            f"  mibeacon_frames_seen={stats['mibeacon_total']}\n"
            f"  embedded_mac_frames_seen={stats['embedded_mac_total']}\n"
            f"  embedded_mac_matches_scale={stats['scale_mac_embedded']}\n"
            f"  decrypt_ok={stats['decrypt_ok']} invalid_tag={stats['decrypt_invalid_tag']} other_error={stats['decrypt_other_error']}\n"
            f"  decoded_s400_objects={stats['s400_objects']}\n"
        ),
        file=sys.stderr,
    )

    if stats["mibeacon_total"] == 0:
        print(
            "No MiBeacon frames were seen. This can happen if the scale isn't advertising (not in weighing window), Bluetooth permission is missing, or you're out of range.",
            file=sys.stderr,
        )
    elif stats["scale_mac_embedded"] == 0 and stats["s400_objects"] == 0:
        print(
            "MiBeacon frames were seen, but none clearly matched/decrypted as your scale. If you saw embedded MACs, verify SCALE_MAC; if you saw invalid_tag, verify BINDKEY_HEX.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    asyncio.run(main())
