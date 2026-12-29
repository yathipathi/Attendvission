import os, threading, webbrowser, time
import uvicorn
from ipaddress import IPv4Address, IPv4Network

if __name__ == "__main__":
    cert, key = os.getenv("AV_TLS_CERT"), os.getenv("AV_TLS_KEY")
    if bool(cert) != bool(key):
        raise SystemExit("Set both AV_TLS_CERT and AV_TLS_KEY for HTTPS")
    host = IPv4Address(os.getenv("AV_HOST", "127.0.0.1"))
    if not host.is_loopback:
        if not cert or not any(
            host in IPv4Network(network)
            for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
        ):
            raise SystemExit(
                "Use a private IPv4 address and a trusted TLS certificate for campus access"
            )
    if host.is_loopback:
        os.environ["AV_FIRST_RUN"] = "1"
    server = uvicorn.Server(
        uvicorn.Config(
            "app:app", proxy_headers=False, host=str(host), port=8000, ssl_certfile=cert, ssl_keyfile=key
        )
    )

    def open_when_ready():
        while not server.started:
            time.sleep(0.2)
        webbrowser.open(("https" if cert else "http") + f"://{host}:8000")

    threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()
