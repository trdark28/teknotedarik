"""TeknoTedarik Enterprise B2B Wholesale Management Platform Launcher."""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser
from pathlib import Path

from backend.config import AppConfig
from backend.server import run_server


def _open_browser_later(url: str) -> None:
    time.sleep(1.1)
    webbrowser.open(url)


def main() -> None:
    root_dir = Path(__file__).resolve().parent
    cfg = AppConfig(root_dir)

    parser = argparse.ArgumentParser(description="TeknoTedarik B2B Toptan Elektronik Yönetim Platformu")
    parser.add_argument("--host", default=cfg.host, help=f"Dinleme adresi (varsayılan: {cfg.host})")
    parser.add_argument("--port", type=int, default=cfg.port, help=f"Port (varsayılan: {cfg.port})")
    parser.add_argument("--no-browser", action="store_true", help="Tarayıcıyı otomatik açma")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}/"
    print("=" * 78)
    print("  TEKNOTEDARIK - KURUMSAL B2B TOPTAN ELEKTRONIK YONETIM PLATFORMU")
    print(f"  Web & PWA Adresi : {url}")
    print(f"  Veritabani       : {cfg.db_path}")
    print(f"  Kurulum Anahtari : {cfg.admin_setup_token}")
    print("=" * 78)

    if not args.no_browser:
        threading.Thread(target=_open_browser_later, args=(url,), daemon=True).start()

    run_server(root_dir, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
