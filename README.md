# Mi Scale S400 exporter (macOS)

This repo contains a small Python script that listens to **Xiaomi Body Composition Scale S400** BLE advertisements and prints the measurement as **JSON**.

It reads the encrypted MiBeacon advertisements and decrypts them using the scale **BLE KEY / bindkey**.

It can also compute additional body metrics (fat %, water %, muscle mass, etc.) from:

- your profile (sex/age/height)
- the scale’s impedance value

Those extra metrics are *computed estimates* (like in Xiaomi Home / other apps), not additional raw sensors.

## Where your measurements are saved (no overwrites)

The exporter writes to a gitignored folder, so your history won’t be committed to git.

- `private/s400_measurements.ndjson` — append-only history (one JSON object per line). **This is your long-term log.**
- `private/s400_latest.json` — last measurement only (overwritten each successful run).
- `private/s400_frames.log` — raw scale frames (debugging / offline decoding).

If you want to back up your history, copy `private/s400_measurements.ndjson` somewhere safe.

## Prereqs

- macOS Bluetooth enabled
- Grant Bluetooth permission to your terminal/VS Code if macOS prompts
- Python >= 3.11 and `uv`
- You need **two values** from Xiaomi:
  - Scale **MAC address** (e.g. `1C:EA:AC:5D:A7:B0`)
  - Scale **BLE KEY** (32 hex chars)

### Get MAC + BLE KEY

The S400 uses encrypted BLE advertisements. The easiest way to obtain the BLE key is:

1. Add the scale to the **Xiaomi Home** app.
2. Perform **one full measurement** in the app (weight + impedance/heart rate depending on your app settings).
3. Use **Xiaomi Cloud Tokens Extractor** to retrieve the scale MAC and BLE KEY:
   - https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor

#### macOS: run Xiaomi Cloud Tokens Extractor

From this repo root:

```bash
mkdir -p tools/xiaomi-cloud-tokens-extractor
cd tools/xiaomi-cloud-tokens-extractor

curl -L -o token_extractor.zip \
   https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor/releases/latest/download/token_extractor.zip

unzip -o token_extractor.zip

cd token_extractor

# Runs in an isolated env with deps from requirements.txt (does not modify this repo's dependencies)
uv run --with-requirements requirements.txt python token_extractor.py
```

The script is interactive (you'll enter your Xiaomi credentials or use QR login). If it prints a captcha URL like `http://127.0.0.1:31415`, open it in your browser, then type the captcha code back into the terminal.

When it lists devices, find the entry for your scale (often:
`NAME: Xiaomi Body Composition Scale S400` or `MODEL: yunmai.scales.ms104`). Copy:

- `MAC: XX:XX:XX:XX:XX:XX`  -> set as `SCALE_MAC` in `private/s400_secrets.py` (recommended; gitignored)
- `BLE KEY: <32 hex chars>` -> set as `BINDKEY_HEX` in `private/s400_secrets.py` (recommended; gitignored)

Note: the BLE key can change if you remove/re-add the scale in Xiaomi Home.

Important operational note (confirmed by multiple projects): the scale typically broadcasts the *useful* measurement data only when it is **not currently connected** to the Xiaomi Home app. Close/kill the Xiaomi Home app while testing.

## Run

### One-time setup

1. Install dependencies:

   ```bash
   uv sync
   ```

2. Configure secrets (recommended: gitignored file)

   Create `private/s400_secrets.py` (folder is gitignored):

   ```python
   SCALE_MAC = "AA:BB:CC:DD:EE:FF"
   BINDKEY_HEX = "0123456789abcdef0123456789abcdef"
   ```

3. Configure your profile (for “all the measurements” / body composition estimates)

   Create `private/s400_profile.py` (folder is gitignored):

   ```python
   USER_SEX = "male"  # or "female"
   USER_AGE_YEARS = 26
   USER_HEIGHT_CM = 172
   ```

4. (Optional but recommended) Confirm you can see the scale advertising

   ```bash
   uv run python s400_monitor.py --verbose --timeout 15
   ```

   You should see at least a few `scale_match=True` lines when the scale is nearby (even without weighing).

### Daily measurement workflow (repeat this each day)

The scale usually broadcasts the **full encrypted measurement** only while you’re weighing, and often only when it is **NOT connected** to Xiaomi Home.

1. Fully kill Xiaomi Home on your phone.
2. Optional but often helps: temporarily disable phone Bluetooth (or enable airplane mode).
3. Start the exporter:

   ```bash
   uv run python s400_export.py
   ```

4. Step on the scale once and wait until it finishes.
5. After the measurement is captured, the script will optionally ask:

   - “Enter Xiaomi Home body fat % … or press Enter to skip”

   If you type a number (e.g. `23.1`), it will be saved into the JSON as `app_fat_percent` so you can compare your app’s value against the computed `fat_percent` later.

6. You’ll get:

   - One JSON line on stdout
   - The same line appended to `private/s400_measurements.ndjson` (history)
   - `private/s400_latest.json` updated with the most recent measurement

Important: don’t do `>> private/s400_measurements.ndjson` yourself — the script already appends there automatically. If you want to capture stdout too, write it to a different file.

## Monitor (is the scale broadcasting?)

If you want a quick way to confirm whether the scale is advertising *any* Xiaomi MiBeacon frames (and whether they decrypt with your bindkey), run:

```bash
uv run python s400_monitor.py
```

- By default it stops early after the first matching/decrypted frame (so you only need one weigh-in).
- Use `--verbose` to see all MiBeacon frames around you.
- Use `--dump-hex` to see the raw MiBeacon service data bytes.

Example:

```bash
uv run python s400_monitor.py --timeout 90 --dump-hex
```

Note: on macOS, BLE libraries often expose a **device UUID** instead of the real MAC address. This script uses the **Xiaomi Home MAC** you configured for decryption; when the MiBeacon frame includes an embedded MAC it will also verify it matches.

When a measurement is captured, it prints a single JSON line like:

```json
{"device_timestamp":1234567890,"heart_rate_bpm":79,"impedance_low_ohm":468.0,"impedance_ohm":509.0,"mac":"1C:EA:AC:5D:A7:B0","profile_id":1,"received_first_unix":1735689600,"received_last_unix":1735689602,"weight_kg":58.1}
```

Operational note: the script prints progress logs ("Listening...", "Partial...") to **stderr** and prints the final JSON measurement to **stdout**. This makes it easy to pipe/parse the JSON output:

```bash
uv run python s400_export.py | jq .
```

It also writes the last captured JSON to `private/s400_latest.json` and appends every captured JSON line to `private/s400_measurements.ndjson` (both under a gitignored folder).

## Viewing / exporting your history

- Show the last measurement:

   ```bash
   cat private/s400_latest.json | jq .
   ```

- Show the last 7 measurements:

   ```bash
   tail -n 7 private/s400_measurements.ndjson | jq .
   ```

- Convert to CSV (example columns; edit as you like):

   ```bash
   jq -r '[.received_last_unix, .weight_kg, .fat_percent, .muscle_mass_kg, .water_percent, .heart_rate_bpm] | @csv' \
      private/s400_measurements.ndjson > private/s400_measurements.csv
   ```

## Troubleshooting

- If it times out: start the script *first*, then weigh again; also ensure Xiaomi Home is fully closed.
- If you see `cryptography.exceptions.InvalidTag`: the BLE key is wrong (or the MAC is wrong).
- If you only ever see RSSI/no data: the scale may be connected to another phone/app/gateway; disconnect/disable those during the measurement.

Note: depending on firmware/settings, the scale may not broadcast both impedance variants; the exporter will stop once it has `weight_kg` and at least one of `impedance_ohm` / `impedance_low_ohm`.
