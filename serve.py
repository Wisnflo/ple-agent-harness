"""PLE competition WebSocket server entrypoint."""
from __future__ import annotations

import taskbridge
from harness import solve


if __name__ == "__main__":
    taskbridge.run(solve)
