import asyncio
import uvicorn
import sys
from pathlib import Path

from services.ssh_sim import start_ssh_server
from services.http_sim import start_http_server
from services.ftp_sim import start_ftp_server
from db.db_manager import init_db


async def start_api():
    config = uvicorn.Config(
        "api.main:app",
        host="0.0.0.0",
        port=5000,
        log_level="warning"
    )
    server = uvicorn.Server(config)
    await server.serve()


async def start_dashboard():
    import http.server
    import threading
    handler = http.server.SimpleHTTPRequestHandler
    httpd = http.server.HTTPServer(("0.0.0.0", 8888), handler)
    httpd.allow_reuse_address = True

    loop = asyncio.get_event_loop()
    import os
    os.chdir("dashboard")
    await loop.run_in_executor(None, httpd.serve_forever)


async def main():
    await init_db()
    print("=== HONEYPOT BASLIYOR ===")
    print("SSH       --> port 2222")
    print("HTTP      --> port 8080")
    print("FTP       --> port 2121")
    print("API       --> port 5000")
    print("Dashboard --> port 8888")
    print("Durdurmak icin Ctrl+C")
    print("========================\n")

    await asyncio.gather(
        start_ssh_server(),
        start_http_server(),
        start_ftp_server(),
        start_api(),
        start_dashboard(),
    )


if __name__ == "__main__":
    asyncio.run(main())
