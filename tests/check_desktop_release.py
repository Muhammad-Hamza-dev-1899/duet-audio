"""Exercise the packaged Linux HTTP boundary with a harmless test audio bridge."""
import http.client
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import zipfile
from urllib.parse import urlsplit


def check():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        with zipfile.ZipFile(root / "releases/Duet-Linux-amd64.zip") as archive:
            archive.extract("Duet", folder)
        app = folder / "Duet"
        app.chmod(0o700)
        (folder / "bridge.py").write_text("import sys\nfor line in sys.stdin: print('{}', flush=True)\n")
        process = subprocess.Popen([app], env={**os.environ, "DUET_NO_BROWSER": "1"},
                                   stdout=subprocess.PIPE, text=True)
        try:
            page = urlsplit(process.stdout.readline().strip())
            assert page.hostname == "127.0.0.1"
            origin = "http://" + page.netloc
            def request(method="POST", body=None, **headers):
                conn = http.client.HTTPConnection(page.netloc, timeout=4)
                conn.request(method, page.path + "control", body or json.dumps({"action":"status"}),
                             {"Content-Type":"application/json", "Origin":origin, **headers})
                resp = conn.getresponse()
                conn.close()
                return resp
            assert request().status == 200
            assert request("GET").status == 403
            assert request(Origin="https://example.invalid").status == 403
            assert request(Host="example.invalid").status == 403
            assert request(**{"Content-Type":"text/plain"}).status == 403
            assert request(body=json.dumps({"action":"status","padding":"x"*8192})).status == 400
            assert request(body='{"action":"status"} extra').status == 400
            assert request(body='{"action":"unknown"}').status == 400
            assert request().getheader("Referrer-Policy") == "no-referrer"
            print("Packaged desktop HTTP boundary checks passed")
        finally:
            process.send_signal(signal.SIGINT)
            process.wait(timeout=8)

if __name__ == "__main__":
    check()
