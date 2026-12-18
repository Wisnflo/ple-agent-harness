"""PLE competition WebSocket server entrypoint for R32."""
from __future__ import annotations

import taskbridge
from harness import solve


if __name__ == "__main__":
    taskbridge.run(solve)
