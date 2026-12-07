import importlib.util
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
import webview


def load_live_server():
    """Load server.py from the folder next to ROMX.exe if present (allows instant updates without rebuilding .exe)."""
    app_root = Path(sys.executable).parent.resolve() if getattr(sys, "frozen", False) else Path(__file__).parent.resolve()
    external_server = app_root / "server.py"
    if external_server.exists():
        spec = importlib.util.spec_from_file_location("live_server", str(external_server))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    import server as bundled_server
    return bundled_server


srv = load_live_server()
PORT = int(os.getenv("ROMFORGE_PORT", "8000"))


def start_server():
    uvicorn.run(srv.app, host="0.0.0.0", port=PORT, log_level="warning")


def wait_for_port(port: int, timeout: float = 10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.15)
    return False


if __name__ == "__main__":
    lan_ip = srv.get_lan_ip()
    print(f"ROMX Studio | PC: http://127.0.0.1:{PORT} | LAN: http://{lan_ip}:{PORT} | Data: {srv.BASE_DIR}")

    threading.Thread(target=start_server, daemon=True).start()
    wait_for_port(PORT)

    webview.create_window(
        title="ROMX Studio",
        url=f"http://127.0.0.1:{PORT}",
        maximized=True,
        min_size=(960, 640),
        background_color="#0b0e14",
    )
    webview.start()
