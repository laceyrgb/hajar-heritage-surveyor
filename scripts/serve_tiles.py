#!/usr/bin/env python3
"""
Local Tile Server for archived satellite tiles.
Serves tiles from data/tile_archive/{provider}/{z}/{x}/{y}.jpg

Usage:
  python scripts/serve_tiles.py          # port 8765
  python scripts/serve_tiles.py --port 9000
"""

import argparse, os
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

TILE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "tile_archive")

class TileHandler(SimpleHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_GET(self):
        tile_path = Path(TILE_DIR) / self.path.lstrip("/")
        if tile_path.exists() and tile_path.suffix in (".jpg", ".png"):
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg" if tile_path.suffix == ".jpg" else "image/png")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(tile_path.read_bytes())
        else:
            self.send_response(404)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    print(f"Tile server: http://localhost:{args.port}/")
    print(f"Serving from: {TILE_DIR}")
    providers = [d for d in Path(TILE_DIR).iterdir() if d.is_dir()] if Path(TILE_DIR).exists() else []
    for p in providers:
        zooms = sorted([d.name for d in p.iterdir() if d.is_dir()])
        tiles = sum(1 for _ in p.rglob("*.jpg"))
        print(f"  {p.name}: {tiles} tiles (z{','.join(zooms)})")
    print(f"\nDashboard URLs:")
    for p in providers:
        print(f"  http://localhost:{args.port}/{p.name}/{{z}}/{{x}}/{{y}}.jpg")

    HTTPServer(("", args.port), TileHandler).serve_forever()


if __name__ == "__main__":
    main()
