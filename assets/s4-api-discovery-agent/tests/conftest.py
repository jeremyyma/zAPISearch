"""Test-directory conftest — adds app/ to sys.path before any test module imports."""
import os
import sys
from pathlib import Path

# Ensure IBD_TESTING is set
os.environ["IBD_TESTING"] = "1"

# Add app/ to sys.path so tool modules are importable as top-level
_APP_DIR = str(Path(__file__).parent.parent / "app")
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)
