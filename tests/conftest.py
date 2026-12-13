# Lets the tests do "from src... import ..." no matter how pytest is started.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
