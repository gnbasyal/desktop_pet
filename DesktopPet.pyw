"""Double-click to start the desktop pet (runs without a console window)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from desktop_pet.main import main  # noqa: E402

sys.exit(main())
