"""仮想の Mac の画面をブラウザに映し、クリックと文字入力を送る小さなサーバー（127.0.0.1:8091）。
画面は screencapture で撮り、操作は cliclick で送る。URL の k が環境変数 VIEW_KEY と合う要求だけを受ける。"""
import hmac
import http.server
import json
import os
import subprocess
import threading
import urllib.parse

KEY = os.environ["VIEW_KEY"]
SCREEN_W = 1920
LOCK = threading.Lock()  # 操作は届いた順に1つずつ送る（同時に送ると文字が混ざる）

PAGE = """<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><title>仮想の Mac</title>
<style>
body{margin:0;background:#222;color:#eee;font:15px/1.6 system-ui,sans-serif}
#bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:8px 12px;background:#333}
#bar input{font:inherit;padding:4px 8px;width:16em}
#bar button{font:inherit;padding:4px 12px;cursor:pointer}
#s{display:block;width:100%;max-width:1600px;margin:0 auto;cursor:crosshair;user-select:none}
#st{margin-left:auto;color:#aaa}
</style></head><body>
<div id="bar">
<span>文字</span><input id="t" autocomplete="off"><button id="tb">送る</button>
<span>パスワード</span><input id="p" type="password" autocomplete="new-password"><button id="pb">送る</button>
<button data-k="return">Enter</button><button data-k="tab">Tab</button><button data-k="delete">1字消す</button><button data-k="esc">Esc</button>
<span id="st"></span>
</div>
<img id="s" alt="Mac の画面">
<script>
const K = new URLSearchParams(location.search).get("k");
const img = document.getElementById("s"), st = document.getElementById("st");
let chain = Promise.resolve();
function act(o){ st.textContent = "送っています"; chain = chain.then(async () => { const r = await fetch("act?k=" + encodeURIComponent(K), {method:"POST", body: JSON.stringify(o)}); st.textContent = r.ok ? "送りました" : "送れませんでした"; }).catch(() => { st.textContent = "送れませんでした"; }); return chain; }
async function loop(){
  for(;;){
    try { const r = await fetch("shot.jpg?k=" + encodeURIComponent(K) + "&t=" + Date.now()); if (r.ok) { const u = URL.createObjectURL(await r.blob()); const old = img.src; img.src = u; if (old) URL.revokeObjectURL(old); } }
    catch(e) {}
    await new Promise(r => setTimeout(r, 400));
  }
}
function pos(e){ const b = img.getBoundingClientRect(); const f = __W__ / b.width; return {x: Math.round((e.clientX - b.left) * f), y: Math.round((e.clientY - b.top) * f)}; }
img.addEventListener("click", e => act(Object.assign({type: "click"}, pos(e))));
img.addEventListener("dblclick", e => act(Object.assign({type: "dclick"}, pos(e))));
img.addEventListener("contextmenu", e => { e.preventDefault(); act(Object.assign({type: "rclick"}, pos(e))); });
document.getElementById("tb").onclick = () => { const v = document.getElementById("t").value; if (v) act({type: "text", text: v}); document.getElementById("t").value = ""; };
document.getElementById("pb").onclick = () => { const v = document.getElementById("p").value; if (v) act({type: "text", text: v}); document.getElementById("p").value = ""; };
document.querySelectorAll("[data-k]").forEach(b => b.onclick = () => act({type: "key", key: b.dataset.k}));
loop();
</script></body></html>""".replace("__W__", str(SCREEN_W))

KEYS = {"return", "tab", "delete", "esc", "arrow-up", "arrow-down", "arrow-left", "arrow-right", "space"}


class H(http.server.BaseHTTPRequestHandler):
    def _ok(self, u):
        k = urllib.parse.parse_qs(u.query).get("k", [""])[0]
        if hmac.compare_digest(k, KEY):
            return True
        self.send_response(403)
        self.end_headers()
        return False

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if not self._ok(u):
            return
        if u.path in ("/", ""):
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif u.path == "/shot.jpg":
            f = "/tmp/view.jpg"
            subprocess.run(["screencapture", "-x", "-C", "-t", "jpg", f])
            subprocess.run(["sips", "--resampleWidth", "1280", f], capture_output=True)
            self._send(200, open(f, "rb").read(), "image/jpeg")
        else:
            self._send(404, b"", "text/plain")

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if not self._ok(u) or u.path != "/act":
            return
        o = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        t = o.get("type")
        if t in ("click", "dclick", "rclick"):
            cmd = ["cliclick", {"click": "c", "dclick": "dc", "rclick": "rc"}[t] + ":%d,%d" % (int(o["x"]), int(o["y"]))]
        elif t == "text":
            cmd = ["cliclick", "t:" + str(o["text"])]
        elif t == "key" and o.get("key") in KEYS:
            cmd = ["cliclick", "kp:" + o["key"]]
        else:
            self._send(400, b"", "text/plain")
            return
        with LOCK:
            subprocess.run(cmd)
        self._send(200, b"{}", "application/json")

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 8091), H).serve_forever()
