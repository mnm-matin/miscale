# Xiaomi S400 Scale Toolkit

A small toolkit for reading measurements from a Xiaomi Body Composition Scale S400.

This started with a very specific annoyance: I bought an S400 in China, then found that using it cleanly in Europe was harder than it should have been. I asked Codex to help turn the scale into something I could actually use. The process was pleasantly low-tech: run a Bluetooth scanner, step on the scale a few times, compare the encrypted packets, and slowly turn the reverse-engineered MiBeacon frames into repeatable Python and Android code.

This is not an official Xiaomi integration. It listens for the scale's encrypted Bluetooth Low Energy advertisements, decrypts S400 measurement frames with your local bindkey, exports JSON, and can optionally compute body-composition estimates from a local profile.

## What Is Included

- Python BLE exporter that writes one JSON measurement and an append-only NDJSON history.
- Python monitor for checking whether the scale is advertising and whether frames decrypt.
- Body-composition estimates from weight, impedance, sex, age, and height.
- Optional FastAPI + SQLite server for private measurement storage.
- Optional static web dashboard served by the FastAPI app.
- Android app that scans the scale, stores measurements locally, and can sync to the server.
- GitHub Actions workflow that builds and uploads the Android debug APK.

## Requirements

- Python 3.11+
- `uv`
- Bluetooth access on the machine running the Python exporter
- Scale MAC address and 32-character BLE bindkey from Xiaomi Home
- Optional: Docker for the server
- Optional: Android SDK for local Android builds

## Getting The Scale Key

The S400 uses encrypted Xiaomi MiBeacon advertisements. You need two values before the exporter or Android app can decode measurements:

- Scale MAC address, for example `AA:BB:CC:DD:EE:FF`
- BLE bindkey, for example `0123456789abcdef0123456789abcdef`

One practical way to get them is:

1. Add the scale to the Xiaomi Home app.
2. Complete one full measurement in the app.
3. Use a Xiaomi cloud token/bindkey extractor to list your devices and copy the scale MAC and BLE key.

Close or kill Xiaomi Home while testing. The useful measurement frames usually appear when the scale is not actively connected to the Xiaomi Home app.

## Setup

Install the Python dependencies:

```bash
uv sync
```

Create `private/s400_secrets.py`:

```python
SCALE_MAC = "AA:BB:CC:DD:EE:FF"
BINDKEY_HEX = "replace_with_your_32_hex_bindkey"
```

Optionally create `private/s400_profile.py` if you want body-composition estimates:

```python
USER_SEX = "female"  # or "male"
USER_AGE_YEARS = 30
USER_HEIGHT_CM = 175
```

Everything under `private/` is ignored by Git.

## Python Exporter

Check whether the scale is advertising:

```bash
uv run python s400_monitor.py --verbose --timeout 15
```

Capture one measurement:

```bash
uv run python s400_export.py
```

Start the exporter first, then step on the scale and wait for the measurement to finish. The exporter prints progress logs to stderr and prints the final measurement JSON to stdout, so it can be piped into other tools:

```bash
uv run python s400_export.py | jq .
```

On each successful capture it writes:

- `private/s400_latest.json`: the latest measurement
- `private/s400_measurements.ndjson`: append-only measurement history
- `private/s400_frames.log`: raw frame debug log for offline decoding

Example JSON shape:

```json
{
  "bmi": 23.6,
  "device_timestamp": 1234567890,
  "fat_percent": 29.4,
  "heart_rate_bpm": 82,
  "impedance_low_ohm": 455.0,
  "impedance_ohm": 612.0,
  "mac": "AA:BB:CC:DD:EE:FF",
  "profile_id": 1,
  "received_last_unix": 1765000000,
  "weight_kg": 72.3
}
```

## Optional Server And Dashboard

The server is meant for a private dashboard, not as a hardened public internet service.

Install server dependencies:

```bash
uv sync --extra server
```

Run locally with an explicit secret:

```bash
SECRET_KEY=replace-with-a-long-random-secret uv run --extra server uvicorn server.main:app --reload
```

Or run with Docker Compose:

```bash
SECRET_KEY=replace-with-a-long-random-secret docker-compose up -d
```

Create a user and API key:

```bash
uv run --extra server python -c "from server.database import create_user; create_user('you@example.com', 'change-this-password')"
uv run --extra server python -c "from server.database import create_device; create_device(1, 'python-exporter')"
```

To sync exporter measurements to the server, install the sync extra and create `private/s400_server.json`:

```bash
uv sync --extra sync
```

```json
{
  "server_url": "https://your-scale-server.example",
  "api_key": "msk_..."
}
```

## Android App

The Android app can scan the S400 directly, store measurements locally, compute body-composition estimates, and optionally sync to the server.

Build a local debug APK:

```bash
cd android
./gradlew assembleDebug
```

The APK is written to `android/app/build/outputs/apk/debug/`. GitHub Actions also builds the debug APK on pushes, pull requests, and manual workflow runs, then uploads it as a short-lived workflow artifact.

Configure the app from its settings screen:

- Scale MAC address
- BLE bindkey
- Optional server URL and API key
- Optional sex, age, and height for body-composition estimates

Android backup is disabled because the app stores bindkeys, API keys, body metrics, and measurement history locally.

## Tests

Run the Python tests with:

```bash
uv run --with pytest pytest tests/
```

The tests cover S400 object parsing, body-composition calculations, JSON output, and sync payload shape.

## Privacy

Treat all of these as sensitive:

- BLE bindkeys
- Scale MAC addresses
- Xiaomi account output from token extractors
- API keys
- Profile data such as sex, age, and height
- Weight, impedance, heart rate, and body-composition history
- Raw BLE frame logs

The repository ignores `private/`, `data/`, `TASK.md`, `PLAN.md`, Android build outputs, local Android SDK settings, APKs, and signing keys. Keep real values out of tracked examples, tests, screenshots, CI logs, and Android resources.

## Notes

- Body-composition values are estimates derived from public Xiaomi-scale formulas and the measured impedance value. They are not medical measurements.
- The S400 may broadcast only partial frames during idle periods. Start scanning before stepping on the scale.
- If decryption fails with an AES-CCM tag error, the bindkey or MAC address is probably wrong.