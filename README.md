# MCK-rejoin — Cloud + Windows edition

A private dashboard and lightweight Android/Termux agent for managing cloud-phone devices and sending Roblox open/rejoin intents. One codebase supports two deployments:

- **Windows local backend:** FastAPI + SQLite (`run.py`, `backend.app`).
- **Render online backend:** FastAPI + PostgreSQL (`app.main`, `render.yaml`).
- **Termux Agent:** same `agent/agent.py` works with either backend.

## Features implemented
- Admin-token protected dashboard and device inventory.
- Enrollment token creates per-device random credentials; only token hashes are stored by backend.
- Device heartbeat and online/offline state.
- Queue commands for a selected phone; command result/history.
- Open Roblox via Android VIEW intent using official `www.roblox.com` URL or `roblox://` URI.
- Capacity setting (default 100 devices).

## Not implemented (do not assume otherwise)
This release does **not** provide live screen streaming/control, arbitrary root shell, remote file browser, autoexec deployment, automatic disconnect detection, guaranteed same-server rejoin, or server hopping. CloudEmulator-specific screen/control APIs require its documented SDK/API and device-side permissions. The agent intentionally does not read Roblox cookies/passwords or run arbitrary shell commands.

## A. Windows local backend
1. Install Python 3.11+ and extract this folder.
2. Open PowerShell in the folder and run `Set-ExecutionPolicy -Scope Process Bypass` if script execution is blocked.
3. Run `./start-windows.ps1`. It asks for two long random secrets on first run. Save them in a password manager.
4. Open `http://127.0.0.1:8765`.
5. For a cloud phone outside the PC LAN, do not expose port 8765 directly. Use a private VPN/tunnel with HTTPS and firewall restrictions. A provider-hosted cloud phone usually cannot reach a home PC's private LAN address without a VPN/tunnel.

## B. Render online backend
1. Push this folder to a private GitHub repository.
2. In Render choose **New → Blueprint**, connect the repository and deploy `render.yaml`.
3. In Render service → Environment, copy `ADMIN_TOKEN` and `ENROLL_TOKEN` and keep both secret.
4. Open the Render service URL. The dashboard is served from `/`.
5. Render PostgreSQL persists device/command data across web-service restarts.

## C. Enroll CloudEmulator / Termux
1. Copy `agent/agent.py` to the cloud phone (e.g. `/sdcard/Download/agent.py`).
2. Open Termux:
   ```sh
   pkg update -y && pkg install python -y
   cp /sdcard/Download/agent.py ~/agent.py
   export MCK_SERVER="https://YOUR-SERVICE.onrender.com"
   export MCK_ENROLL_TOKEN="YOUR_ENROLL_TOKEN"
   export MCK_DEVICE_NAME="Cloud Phone 01"
   python ~/agent.py setup
   python ~/agent.py
   ```
3. For Windows backend, set `MCK_SERVER` to a reachable secure HTTPS/VPN address, not `127.0.0.1` unless Termux runs on the same device.
4. The agent saves its unique device token in `~/.mck_rejoin.json` with owner-only permissions. Back up securely; do not share it.

## API compatibility
The common API keeps `/api/enroll`, `/api/devices`, `/api/commands`, `/api/agent/{id}/heartbeat`, `/api/agent/{id}/commands`, and command result routes. It accepts the previous local agent's enrollment and heartbeat shape. The previous Render MVP's `/api/devices/enroll` admin enrollment route is replaced by the shared enrollment-token flow; re-enroll devices through the dashboard's Agent setup tab.

## Security
- Use separate high-entropy `ADMIN_TOKEN` and `ENROLL_TOKEN` values.
- Use HTTPS for public connectivity; never publish the local SQLite database or expose an unauthenticated admin dashboard.
- Enrollment issues a new device token for that device ID, invalidating the old one.
- Device deletion removes its command history via foreign-key cascade.
- Keep the enrollment token private; anyone holding it can enroll devices until capacity is reached.
