import asyncio
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from db.db_manager import (
    init_db, new_session_id,
    log_connection, close_connection,
    log_credential, log_alert
)

PORT = 2121

FAKE_FILES = [
    "-rw-r--r-- 1 root root  4096 Jan 01 00:00 passwords.txt",
    "-rw-r--r-- 1 root root  8192 Jan 01 00:00 backup.zip",
    "-rw-r--r-- 1 root root  1024 Jan 01 00:00 config.ini",
    "-rw-r--r-- 1 root root  2048 Jan 01 00:00 database.sql",
    "drwxr-xr-x 2 root root  4096 Jan 01 00:00 private",
]


async def handle_ftp(reader, writer):
    client_ip, client_port = writer.get_extra_info("peername")
    session_id = new_session_id()
    await log_connection(session_id, client_ip, client_port, PORT, "ftp")
    print(f"[FTP] Yeni baglanti: {client_ip}:{client_port}")

    username = None
    authenticated = False
    data_host = None
    data_port = None

    async def send(msg):
        writer.write((msg + "\r\n").encode())
        await writer.drain()

    try:
        await send("220 FTP Server Ready")

        while True:
            try:
                line = await asyncio.wait_for(reader.readline(), timeout=60)
            except asyncio.TimeoutError:
                break
            if not line:
                break

            cmd_line = line.decode("utf-8", errors="replace").strip()
            if not cmd_line:
                continue

            parts = cmd_line.split(" ", 1)
            cmd = parts[0].upper()
            arg = parts[1] if len(parts) > 1 else ""

            print(f"[FTP] {client_ip} --> {cmd_line}")

            if cmd == "USER":
                username = arg
                await send("331 Password required")

            elif cmd == "PASS":
                await log_credential(session_id, client_ip, "ftp", username, arg, success=True)
                print(f"[FTP] Credential: {username}/{arg}")
                authenticated = True
                await send("230 Login successful")

            elif cmd == "SYST":
                await send("215 UNIX Type: L8")

            elif cmd == "FEAT":
                writer.write(b"211-Features:\r\n PORT\r\n PASV\r\n211 End\r\n")
                await writer.drain()

            elif cmd == "PWD":
                await send('257 "/" is current directory')

            elif cmd == "CWD":
                await send("250 Directory successfully changed")

            elif cmd == "TYPE":
                await send("200 Switching to Binary mode")

            # Aktif mod — client bize data portu söylüyor
            elif cmd == "PORT":
                parts2 = arg.split(",")
                if len(parts2) == 6:
                    data_host = ".".join(parts2[:4])
                    data_port = int(parts2[4]) * 256 + int(parts2[5])
                await send("200 PORT command successful")

            # Pasif mod — biz port açıyoruz
            elif cmd == "PASV":
                await send("227 Entering Passive Mode (127,0,0,1,8,7)")

            elif cmd in ("LIST", "NLST"):
                if not authenticated:
                    await send("530 Not logged in")
                    continue

                await log_alert("ftp_listing", f"{client_ip} FTP dizin listesi istedi",
                               "medium", client_ip, session_id)

                # Aktif modda data bağlantısı aç
                if data_host and data_port:
                    try:
                        dr, dw = await asyncio.open_connection(data_host, data_port)
                        await send("150 Here comes the directory listing")
                        for f in FAKE_FILES:
                            dw.write((f + "\r\n").encode())
                        await dw.drain()
                        dw.close()
                        await send("226 Directory send OK")
                    except Exception as e:
                        await send("425 Can't open data connection")
                else:
                    # Data bağlantısı yoksa inline gönder
                    await send("150 Here comes the directory listing")
                    for f in FAKE_FILES:
                        await send(f)
                    await send("226 Directory send OK")

            elif cmd == "RETR":
                print(f"[FTP] {client_ip} dosya indirmeye calisiyor: {arg}")
                await log_alert("ftp_download", f"{client_ip} dosya indirmeye calisti: {arg}",
                               "high", client_ip, session_id)
                await send("550 Failed to open file")

            elif cmd == "STOR":
                await send("550 Permission denied")

            elif cmd == "QUIT":
                await send("221 Goodbye")
                break

            else:
                await send("502 Command not implemented")

    except Exception as e:
        print(f"[FTP] Hata ({client_ip}): {e}")
    finally:
        writer.close()
        await close_connection(session_id)
        print(f"[FTP] Baglanti kapandi: {client_ip}")


async def start_ftp_server():
    server = await asyncio.start_server(handle_ftp, "0.0.0.0", PORT)
    print(f"[FTP] Honeypot dinleniyor --> 0.0.0.0:{PORT}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(start_ftp_server())
