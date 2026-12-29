"""Local, read-only metrics endpoint for Nietzsche Console. Uses Python 3.8+.

    from nietzsche_monitor import TrainingMonitor
    monitor = TrainingMonitor("My model").start()
    # Add inside your loop, after computing metrics.
    monitor.log(epoch=epoch, step=step, loss=float(loss))
    # After training. Keep the process alive for the last poll.
    monitor.finish()

For a hosted trainer, call snapshot() from your existing authenticated HTTPS
GET endpoint instead of starting the loopback server. See README.md.
"""
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import secrets
import threading

CONSOLE = "https://nietzschesystems.github.io"
FIELDS = {"epoch", "step", "total_epochs", "total_steps", "loss", "val_loss",
          "accuracy", "learning_rate", "perplexity", "checkpoint"}
STATES = {"training", "evaluating", "saving", "paused", "completed", "failed"}


# The Colab frame reads its own kernel origin. No notebook key crosses into
# Console. The user opens a specific Console tab and accepts there as well.
_PANEL = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="referrer" content="no-referrer">
<style>
body{background:#121923;color:#e8eef7;font:14px system-ui;padding:15px;border-radius:12px;margin:0}
button{padding:10px 15px;margin:0 8px 10px 0;color:#111827;border:0;background:#f4cc7f;font:600 14px system-ui;border-radius:9px;cursor:pointer}
button+button{background:#d6e1ef}p{margin:6px 0;color:#c6d3e4}
</style>
<button id="open">Open Training Monitor ↗</button><button id="stop">Stop sharing</button>
<p id="note">Share progress with one Nietzsche Console tab. Keep this output open during training.</p>
<script>
const origin='https://nietzschesystems.github.io',note=document.getElementById('note');
let peer=null,timer=null;
function stop(){clearInterval(timer);peer=null;note.textContent='Sharing stopped.'}
function offer(){
 if(!peer||peer.closed){stop();return}
 peer.postMessage('nietzsche-offer-v1',origin);
}
document.getElementById('stop').onclick=stop;
document.getElementById('open').onclick=()=>{
 stop();
 peer=window.open(origin+'/Nietzsche-Console/#monitor','_blank');
 if(!peer){note.textContent='Allow the Console tab to open, then try again.';return}
 note.textContent='Sign in and choose Connect notebook in the new Console tab.';
 timer=setInterval(offer,1800);
};
window.addEventListener('message',async e=>{
 if(!peer||e.origin!==origin||e.source!==peer||e.data!=='nietzsche-read-v1'||!e.ports[0])return;
 const channel=e.ports[0],target=peer;
 try{
  const res=await fetch('/metrics',{headers:{'X-Trainer-Key':'KEY_PLACEHOLDER'},cache:'no-store',redirect:'error'});
  if(!res.ok)throw Error();
  const data=await res.json();
  if(peer===target){
   channel.postMessage(data);
   note.textContent='Sharing training metrics with your Console tab. Last read '+new Date().toLocaleTimeString();
  }
 }catch{channel.postMessage(null);note.textContent='Unable to reach the kernel. Check the runtime.'}
 finally{channel.close()}
});
</script></html>"""


class TrainingMonitor:
    """One run. No access to your model, checkpoints, datasets, or workspace."""
    def __init__(self, name):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("Use a run name of 1 to 80 characters.")
        self.name = name.strip()
        self._history = deque(maxlen=120)
        self._lock = threading.Lock()
        self._http = None
        self._key = None
        self._panel = None
        self._checkpoint = None
        self.run_id = secrets.token_hex(12)

    def log(self, *, status="training", **metrics):
        """Send scalar values. Accuracy is a fraction from 0 to 1."""
        if status not in STATES or metrics.keys() - FIELDS:
            raise ValueError("Unsupported status or metric.")
        row = {"status": status}
        for k, v in metrics.items():
            if v is None:
                continue
            if k == "checkpoint":
                if (not isinstance(v, str) or not 1 <= len(v) <= 100 or
                        not v.isprintable() or any(c in v for c in "/\\?#")):
                    raise ValueError("Use a short checkpoint label, never a path or URL.")
            else:
                if isinstance(v, (bool, str)):
                    raise ValueError("Expected a number for " + k)
                v = float(v)
                if not math.isfinite(v) or (k not in ("loss", "val_loss") and v < 0):
                    raise ValueError("Invalid " + k)
                if k == "accuracy" and v > 1:
                    raise ValueError("Use an accuracy fraction from 0 to 1.")
                if k in ("step", "total_steps", "total_epochs"):
                    if not v.is_integer() or v > 9007199254740991 or (k.startswith("total") and not v):
                        raise ValueError("Invalid " + k)
                    v = int(v)
            row[k] = v
        with self._lock:
            if "checkpoint" in row:
                self._checkpoint = row["checkpoint"]
            if self._checkpoint:
                row["checkpoint"] = self._checkpoint
            if self._history:
                for k in ("epoch", "step", "total_epochs", "total_steps"):
                    if k not in row and k in self._history[-1]:
                        row[k] = self._history[-1][k]
            row["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            self._history.append(row)

    def finish(self):
        """Mark completion without fabricating an evaluation or checkpoint."""
        self.log(status="completed")

    def snapshot(self):
        with self._lock:
            return {"name": self.name, "run_id": self.run_id,
                    "history": [dict(row) for row in self._history]}

    def rotate_key(self):
        """Invalidate the previous key and print the replacement locally."""
        if not self._http:
            raise RuntimeError("Start the monitor first.")
        self._key = secrets.token_urlsafe(32)
        if self._panel:
            self._show_panel()
            return
        print("Training Monitor > Connect trainer")
        print("Metrics URL    http://127.0.0.1:%d/metrics" % self._http.server_port)
        print("Read key       " + self._key)
        print("Keep this key private. Do not share terminal or notebook output.")

    def start_colab(self):
        """Open a private in-notebook panel in a Colab runtime."""
        from google.colab import output
        if self._http:
            raise RuntimeError("Close the existing monitor before switching modes.")
        self._panel = output
        return self.start()

    def _show_panel(self):
        self._panel_path = "/panel-" + secrets.token_hex(24)
        self._panel.serve_kernel_port_as_iframe(self._http.server_port,
            path=self._panel_path, height="165", cache_in_notebook=False)

    def start(self, port=0):
        """Listen on this machine only. The default port is assigned by the OS."""
        if self._http:
            return self
        monitor = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, code, data=None):
                raw = json.dumps(data, allow_nan=False).encode() if data is not None else b""
                self.send_response(code)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Vary", "Origin")
                if self.headers.get("Origin") == CONSOLE:
                    self.send_header("Access-Control-Allow-Origin", CONSOLE)
                    self.send_header("Access-Control-Allow-Headers", "Authorization")
                    self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
                    if self.headers.get("Access-Control-Request-Private-Network") == "true":
                        self.send_header("Access-Control-Allow-Private-Network", "true")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if raw:
                    self.wfile.write(raw)

            def allowed(self):
                return (self.path == "/metrics" and self.headers.get("Origin") == CONSOLE
                        and self.headers.get("Host") == "127.0.0.1:%d" % self.server.server_port)

            def do_OPTIONS(self):
                self.reply(204 if self.allowed() else 403)

            def do_GET(self):
                if monitor._panel:
                    if self.path == getattr(monitor, "_panel_path", None) and monitor._key:
                        html = _PANEL.replace("KEY_PLACEHOLDER", monitor._key).encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Referrer-Policy", "no-referrer")
                        self.send_header("Content-Length", str(len(html)))
                        self.end_headers()
                        return self.wfile.write(html)
                    key = monitor._key
                    supplied = self.headers.get("X-Trainer-Key", "").encode()
                    if self.path != "/metrics" or not key or not secrets.compare_digest(supplied, key.encode()):
                        return self.reply(403)
                    return self.reply(200, monitor.snapshot())
                if not self.allowed():
                    return self.reply(403)
                auth = self.headers.get("Authorization", "")
                key = monitor._key
                if not key or not secrets.compare_digest(auth.encode(), ("Bearer " + key).encode()):
                    return self.reply(401)
                self.reply(200, monitor.snapshot())

        self._http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=self._http.serve_forever, daemon=True).start()
        self.rotate_key()
        return self

    def close(self):
        self._key = None
        if self._http:
            self._http.shutdown()
            self._http.server_close()
            self._http = None
            self._panel = None


if __name__ == "__main__":
    import time
    import argparse
    parser = argparse.ArgumentParser(description="Try a clearly labeled sample run on this computer.")
    parser.add_argument("--demo", action="store_true", help="Use illustrative data only.")
    if not parser.parse_args().demo:
        parser.print_help()
    else:
        monitor = TrainingMonitor("Demo · simulated training").start()
        try:
            for step in range(1, 61):
                monitor.log(epoch=1+(step-1)//10, total_epochs=6, step=step, total_steps=60,
                            loss=3/(1+step/18), accuracy=0.1+step/100,
                            checkpoint="epoch-%d" % (step//10) if step % 10 == 0 else None)
                time.sleep(2)
            monitor.finish()
            print("Demo complete. Press Ctrl+C to close the monitor.")
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            monitor.close()
