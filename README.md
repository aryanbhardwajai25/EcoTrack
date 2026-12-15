# EcoTrack

EcoTrack is a Python 3.10+ Flask application for hostel students to track activity-based carbon footprints. It uses Jinja templates, SQLite (`sqlite3`), and configured emission factors in `config/emission_factors.json`. Its activity models cover transport, electricity, food, and waste. The simulator compares what-if scenarios on copied activity logs and does not change saved records.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FLASK_DEBUG = "1"
python main.py
```

Open http://127.0.0.1:5000. In production, set `ECOTRACK_SECRET_KEY` to a strong random secret and leave `FLASK_DEBUG` unset. The development secret fallback is enabled only when `FLASK_DEBUG` is truthy.

## Tests

```powershell
pytest
```

The SQLite database is stored at `data/ecotrack.db` by default. The app initializes its schema when it starts.
