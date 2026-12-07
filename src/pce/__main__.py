"""Lets you run:  python -m pce   (see cli.py for the commands)

The .env file is read here, not in cli.main, so the tests (which call cli.main) never pick up
a real key.
"""

import sys

from pce.cli import main
from pce.settings import load_dotenv

load_dotenv()
sys.exit(main())
