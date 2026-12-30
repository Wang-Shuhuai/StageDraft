"""Run the local test suite without contacting any model provider."""
import sys
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(BASE / "src"))
    suite = unittest.defaultTestLoader.discover(str(BASE / "tests"))
    raise SystemExit(not unittest.TextTestRunner(verbosity=0).run(suite).wasSuccessful())
