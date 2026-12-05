"""仮想の Mac を外から操作するための小さなサーバー。X-Token が合う要求だけを受ける。
POST /exec {"cmd":..., "timeout":秒} でコマンドを実行、GET /shot で画面の PNG、GET /get?path= と POST /put?path= でファイルの出し入れ。"""
import hmac
import http.server
import json
import os
import subprocess
import urllib.parse

TOKEN = os.environ["CTRL_TOKEN"]


class H(http.server.BaseHTTPRequestHandler):
    def _ok(self):
        if hmac.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return True
        self.send_response(403)
        self.end_headers()
        return False

    def _send(self, code, body, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self._ok():
            return
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        u = urllib.parse.urlparse(self.path)
        if u.path == "/exec":
            req = json.loads(data)
            try:
                p = subprocess.run(["/bin/bash", "-lc", req["cmd"]], capture_output=True, timeout=req.get("timeout", 120))
                out = {"code": p.returncode, "out": p.stdout.decode("utf-8", "replace")[-30000:], "err": p.stderr.decode("utf-8", "replace")[-8000:]}
            except subprocess.TimeoutExpired:
                out = {"code": -1, "err": "timeout"}
            self._send(200, json.dumps(out, ensure_ascii=False).encode())
        elif u.path == "/put":
            path = urllib.parse.parse_qs(u.query)["path"][0]
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            self._send(200, b'{"ok":true}')
        else:
            self._send(404, b"{}")

    def do_GET(self):
        if not self._ok():
            return
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/shot":
            f = "/tmp/shot.png"
            subprocess.run(["screencapture", "-x", "-t", "png", f])
            self._send(200, open(f, "rb").read(), "image/png")
        elif u.path == "/get":
            try:
                self._send(200, open(q["path"][0], "rb").read(), "application/octet-stream")
            except OSError as e:
                self._send(404, str(e).encode(), "text/plain")
        else:
            self._send(404, b"{}")

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 8088), H).serve_forever()
