import os
import uvicorn

if not os.getenv("ADMIN_TOKEN") or not os.getenv("ENROLL_TOKEN"):
    raise SystemExit("Set ADMIN_TOKEN and ENROLL_TOKEN before starting MCK-rejoin.")
uvicorn.run("backend.app:app", host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "8765")))
