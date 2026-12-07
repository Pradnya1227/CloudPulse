# CloudPulse Monitoring Agent

Lightweight, cross-platform Python agent that collects real host telemetry via `psutil` and transmits metrics over outbound HTTPS/HTTP to the CloudPulse backend (`POST /api/v1/metrics/ingest`). No inbound ports are required on monitored machines.

## Supported Platforms

- **Windows 10 / 11** (uses `HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Cryptography\MachineGuid` and system drive disk usage by default)
- **Linux** (uses `/etc/machine-id` and `/` disk usage by default, with fallback to `.cloudpulse_machine_id`)

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `CLOUDPULSE_API_URL` | Yes | — | Backend base URL (`http://localhost:8000` locally, `https://<backend>` in production) |
| `CLOUDPULSE_AGENT_TOKEN` | Yes | — | Registered machine Bearer token (`cp_agt_...`) |
| `CLOUDPULSE_MACHINE_ID` | No | `None` | Optional registered machine UUID for strict ownership enforcement |
| `COLLECTION_INTERVAL_SECONDS` | No | `10` | Sampling and submission cadence in seconds |
| `HTTP_TIMEOUT_SECONDS` | No | `15` | Per-request HTTP timeout |
| `MAX_RETRIES` | No | `3` | Retry count per cycle with exponential backoff + jitter |
| `RETRY_BASE_SECONDS` | No | `2` | Initial backoff delay before retries |
| `AGENT_DISK_PATH` | No | Auto (`C:\` / `/`) | Disk mount/drive to monitor |
| `AGENT_LOG_LEVEL` | No | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

## Quick Start (Windows PowerShell)

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with CLOUDPULSE_API_URL and CLOUDPULSE_AGENT_TOKEN
python main.py
```

Press `Ctrl+C` for graceful shutdown.

## Quick Start (Linux)

```bash
cd agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with CLOUDPULSE_API_URL and CLOUDPULSE_AGENT_TOKEN
python main.py
```

## Running Unit Tests

```powershell
cd agent
.\.venv\Scripts\python.exe -m pytest tests -v
```
