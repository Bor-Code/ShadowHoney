import asyncio
import json
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from db.db_manager import (
    init_db, new_session_id,
    log_connection, close_connection,
    log_http_request, log_alert
)

PORT = 8080

# Saldırganların sıkça aradığı path'ler ve sahte yanıtlar
FAKE_PAGES = {
    "/admin": "<html><body><h1>Admin Panel</h1><form><input name='user'/><input name='pass' type='password'/><button>Login</button></form></body></html>",
    "/wp-login.php": "<html><body><h1>WordPress Login</h1><form><input name='log'/><input name='pwd' type='password'/><button>Log In</button></form></body></html>",
    "/phpmyadmin": "<html><body><h1>phpMyAdmin</h1><form><input name='pma_username'/><input name='pma_password' type='password'/><button>Go</button></form></body></html>",
    "/.env": "DB_HOST=localhost\nDB_USER=root\nDB_PASS=supersecret123\nAPP_KEY=base64:abc123\nSECRET_KEY=mygosecretkey",
    "/config.php": "<?php\n$db_host='localhost';\n$db_user='root';\n$db_pass='secret';\n?>",
    "/login": "<html><body><h1>Login</h1><form method='POST'><input name='username'/><input name='password' type='password'/><button>Login</button></form></body></html>",
    "/backup.zip": "",
    "/shell.php": "<?php system($_GET['cmd']); ?>",
    "/robots.txt": "User-agent: *\nDisallow: /admin\nDisallow: /config\nDisallow: /backup",
}

DEFAULT_PAGE = "<html><body><h1>404 Not Found</h1></body></html>"

# Hangi path'ler yüksek alarm tetikler
HIGH_ALERT_PATHS = ["/.env", "/config.php", "/shell.php", "/backup.zip"]


async def handle_http(reader, writer):
    client_ip, client_port = writer.get_extra_info("peername")
    session_id = new_session_id()

    await log_connection(session_id, client_ip, client_port, PORT, "http")

    try:
        # HTTP isteğini oku
        raw = await asyncio.wait_for(reader.read(4096), timeout=10)
        if not raw:
            return

        request = raw.decode("utf-8", errors="replace")
        lines = request.split("\r\n")

        if not lines:
            return

        # İlk satır: "GET /admin HTTP/1.1"
        first_line = lines[0].split(" ")
        if len(first_line) < 2:
            return

        method = first_line[0]   # GET, POST, vb.
        full_path = first_line[1] # /admin?user=x

        # Path ve query string'i ayır
        if "?" in full_path:
            path, query_string = full_path.split("?", 1)
        else:
            path, query_string = full_path, None

        # Header'ları parse et
        headers = {}
        body = None
        header_done = False

        for i, line in enumerate(lines[1:], 1):
            if line == "":
                # Boş satır: header bitti, body başlıyor
                body = "\r\n".join(lines[i+1:]).strip() or None
                break
            if ":" in line:
                key, val = line.split(":", 1)
                headers[key.strip()] = val.strip()

        # Severity belirle
        severity = "high" if path in HIGH_ALERT_PATHS else "medium"
        status_code = 200 if path in FAKE_PAGES else 404

        # Veritabanına kaydet
        await log_http_request(
            src_ip=client_ip,
            method=method,
            path=path,
            headers=headers,
            body=body,
            status_code=status_code,
            session_id=session_id,
        )

        print(f"[HTTP] {client_ip} --> {method} {path} "
              f"({'YUKSEK ALARM' if severity == 'high' else 'normal'})")

        # POST isteğinde body varsa logla (credential olabilir)
        if method == "POST" and body:
            print(f"[HTTP] POST verisi [{client_ip}]: {body}")
            await log_alert(
                alert_type="credential_attempt",
                message=f"{client_ip} {path} adresine POST gonderdi: {body[:100]}",
                severity="high",
                src_ip=client_ip,
                session_id=session_id,
            )

        # Yüksek alarm path'leri
        if severity == "high":
            await log_alert(
                alert_type="sensitive_path",
                message=f"{client_ip} hassas path'e erismeye calisti: {path}",
                severity="high",
                src_ip=client_ip,
                session_id=session_id,
            )

        # Sahte yanıt gönder
        page = FAKE_PAGES.get(path, DEFAULT_PAGE)
        response = (
            f"HTTP/1.1 {status_code} {'OK' if status_code == 200 else 'Not Found'}\r\n"
            f"Content-Type: text/html\r\n"
            f"Server: Apache/2.4.41 (Ubuntu)\r\n"
            f"Content-Length: {len(page)}\r\n"
            f"\r\n"
            f"{page}"
        )

        writer.write(response.encode())
        await writer.drain()

    except asyncio.TimeoutError:
        pass
    except Exception as e:
        print(f"[HTTP] Hata ({client_ip}): {e}")
    finally:
        writer.close()
        await close_connection(session_id)


async def start_http_server():
    await init_db()

    server = await asyncio.start_server(
        handle_http, "0.0.0.0", PORT
    )

    print(f"[HTTP] Honeypot dinleniyor --> 0.0.0.0:{PORT}")
    print("[HTTP] Durdurmak icin Ctrl+C\n")

    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(start_http_server())
