"""Liveness check: exit 0 if the worker loop has completed recently, 1 if it looks stuck.

Used by the Docker HEALTHCHECK and the Kubernetes liveness probe. It only checks that
the loop is turning; a database outage is not a reason to restart the worker.
"""

import os
import sys
import time
from pathlib import Path

MAX_AGE_SECONDS = int(os.environ.get("HEARTBEAT_MAX_AGE", "60"))


def main() -> int:
    path = Path(os.environ.get("HEARTBEAT_FILE", "/tmp/worker-heartbeat"))  # noqa: S108
    try:
        age = time.time() - path.stat().st_mtime
    except FileNotFoundError:
        print("no heartbeat yet")
        return 1
    if age > MAX_AGE_SECONDS:
        print(f"heartbeat is {age:.0f}s old")
        return 1
    print(f"ok ({age:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
