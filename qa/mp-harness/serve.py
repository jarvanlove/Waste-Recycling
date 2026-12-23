# -*- coding: utf-8 -*-
"""托架静态与 API 代理服务器（只代理到指定的隔离临时后端端口，绝不默认连开发库 8000）。

用法：python qa/mp-harness/serve.py --port 8788 --api-port 8037
"""
import argparse
import http.server
import pathlib
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
MP_OUT = pathlib.Path(__file__).resolve().parent / "dist"
ASSETS = ROOT / "miniprogram" / "assets"


def make_handler(api_port: int):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _proxy_api(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else None
            headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection", "content-length")}
            req = urllib.request.Request(f"http://127.0.0.1:{api_port}" + self.path, data=body, headers=headers, method=self.command)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = resp.read()
                    self.send_response(resp.status)
                    for k, v in resp.headers.items():
                        if k.lower() not in ("transfer-encoding", "connection"):
                            self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(data)
            except urllib.error.HTTPError as e:
                data = e.read()
                self.send_response(e.code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)

        def _serve_file(self, path: pathlib.Path, ctype: str):
            if not path.exists() or not path.is_file():
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(path.read_bytes())

        def _handle(self):
            clean = self.path.split("?")[0]
            if clean.startswith("/api/"):
                self._proxy_api()
                return
            if clean.startswith("/mp/assets/"):
                rel = clean[len("/mp/assets/"):]
                ext = pathlib.Path(rel).suffix.lower()
                ctype = "image/png" if ext == ".png" else ("image/svg+xml" if ext == ".svg" else "image/jpeg")
                self._serve_file(ASSETS / rel, ctype)
                return
            rel = clean[len("/mp/"):] if clean.startswith("/mp/") else (clean.lstrip("/") or "home.html")
            target = (MP_OUT / rel).resolve()
            if MP_OUT.resolve() not in target.parents and target != MP_OUT.resolve():
                self.send_response(403)
                self.end_headers()
                return
            ctype = "text/html; charset=utf-8" if target.suffix == ".html" else ("application/javascript; charset=utf-8" if target.suffix == ".js" else "application/octet-stream")
            self._serve_file(target, ctype)

        do_GET = _handle
        do_POST = _handle
        do_PUT = _handle
        do_DELETE = _handle
        do_PATCH = _handle

    return Handler


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--api-port", type=int, required=True, help="隔离临时后端端口（禁止 8000）")
    args = ap.parse_args()
    if args.api_port == 8000:
        raise SystemExit("拒绝代理到开发库端口 8000")
    http.server.ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.api_port)).serve_forever()
