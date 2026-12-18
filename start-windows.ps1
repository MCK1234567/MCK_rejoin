$ErrorActionPreference = 'Stop'
if (-not $env:ADMIN_TOKEN) { $env:ADMIN_TOKEN = Read-Host 'Enter ADMIN_TOKEN (long random secret)' }
if (-not $env:ENROLL_TOKEN) { $env:ENROLL_TOKEN = Read-Host 'Enter ENROLL_TOKEN (long random secret)' }
if (-not (Test-Path '.venv')) { py -3 -m venv .venv }
& .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
