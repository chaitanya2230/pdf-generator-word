import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# Ensure serverless storage defaults to /tmp on Vercel
os.environ.setdefault("VERCEL", "1")

from app.main import app  # noqa: E402, F401
