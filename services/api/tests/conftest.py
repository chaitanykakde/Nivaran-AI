"""Make the API package importable as top-level modules (main, domain, ...)."""

import pathlib
import sys

API_DIR = pathlib.Path(__file__).resolve().parents[1]  # services/api
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))
