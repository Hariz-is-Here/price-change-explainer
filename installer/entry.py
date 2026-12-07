"""Entry point for the PyInstaller build. It only starts the launcher.

If the app fails to start, the console window would close before anyone could read why, so the
error is printed and the window waits for Enter.
"""

import traceback

from pce.launcher import main

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        input("\nThe app could not start. Press Enter to close this window.")
