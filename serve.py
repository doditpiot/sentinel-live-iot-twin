"""Start Sentinel with its web dashboard.

    python serve.py

Then open the printed URL. Each machine streams live telemetry; click a
machine to inject a fault, watch it overheat, and watch the detector flag it
before alerts arrive over STOMP.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sentinel.system import System


def main():
    system = System(web_port=8000).start()
    url = f"http://127.0.0.1:{system.web_port}"
    print("\n  Sentinel is running.")
    print(f"  Dashboard:  {url}\n")
    print("  Open it in a browser, then click a machine to inject a fault")
    print("  and watch the anomaly detector react in real time.")
    print("  Ctrl-C to stop.\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n  stopping...")
        system.stop()


if __name__ == "__main__":
    main()
