import asyncio
import socket
import threading
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import paramiko
from logger.alert_engine import check_dangerous_command, check_new_ip, check_brute_force
from db.db_manager import (
    init_db, new_session_id,
    log_connection, close_connection,
    log_credential, log_command, log_alert
)

PORT = 2222
HOST_KEY_PATH = str(Path(__file__).parent.parent / "server.key")
MAX_FAILED_ATTEMPTS = 3

FAKE_PROMPT = "root@ubuntu-server:~# "

FAKE_RESPONSES = {
    "ls":       "bin  boot  dev  etc  home  lib  media  mnt  opt  proc  root  run  srv  sys  tmp  usr  var",
    "ls -la":   "total 64\ndrwxr-xr-x 2 root root 4096 Jan 1 00:00 .\ndrwxr-xr-x 18 root root 4096 Jan 1 00:00 ..",
    "whoami":   "root",
    "id":       "uid=0(root) gid=0(root) groups=0(root)",
    "pwd":      "/root",
    "uname -a": "Linux ubuntu-server 5.15.0-91-generic x86_64 GNU/Linux",
    "hostname": "ubuntu-server",
    "cat /etc/passwd": "root:x:0:0:root:/root:/bin/bash\ndaemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin",
}

DEFAULT_RESPONSE = "bash: {cmd}: command not found"


class SSHServer(paramiko.ServerInterface):
    def __init__(self, client_ip):
        self.client_ip = client_ip
        self.attempt_count = 0
        self.username = None
        self.password = None
        self.shell_event = threading.Event()
        self.credentials_queue = []

    def check_channel_request(self, kind, chanid):
        if kind == "session":
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username, password):
        self.attempt_count += 1
        self.credentials_queue.append((username, password, self.attempt_count))

        if self.attempt_count >= MAX_FAILED_ATTEMPTS:
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_shell_request(self, channel):
        self.shell_event.set()
        return True

    def get_allowed_auths(self, username):
        return "password"


async def handle_connection(client_socket, client_ip, client_port, host_key):
    session_id = new_session_id()
    print(f"[SSH] Yeni baglanti: {client_ip}:{client_port}")

    await log_connection(session_id, client_ip, client_port, PORT, "ssh")

    transport = None
    try:
        transport = paramiko.Transport(client_socket)
        transport.add_server_key(host_key)
        server = SSHServer(client_ip)
        transport.start_server(server=server)

        channel = transport.accept(timeout=60)
        if channel is None:
            print(f"[SSH] {client_ip} kanal acilamadi")
            return

        await asyncio.sleep(0.5)

        for (username, password, attempt_no) in server.credentials_queue:
            success = (attempt_no >= MAX_FAILED_ATTEMPTS)
            await log_credential(
                session_id=session_id,
                src_ip=client_ip,
                protocol="ssh",
                username=username,
                password=password,
                success=success,
            )
            print(f"[SSH] {client_ip} --> {username}/{password} "
                  f"({'SAHTE BASARI' if success else 'basarisiz'})")

        if server.attempt_count >= 3:
            await log_alert(
                alert_type="brute_force",
                message=f"{client_ip} SSH'a {server.attempt_count} kez sifre denedi",
                severity="high",
                src_ip=client_ip,
                session_id=session_id,
            )

        server.shell_event.wait(timeout=10)

        welcome = (
            "Welcome to Ubuntu 22.04.3 LTS\r\n"
            "Last login: Mon Jan 1 00:00:00 2024\r\n"
        )
        channel.send(welcome)
        channel.send(FAKE_PROMPT)

        command_buffer = ""

        while True:
            if not channel.recv_ready():
                await asyncio.sleep(0.1)
                continue

            data = channel.recv(1024)
            if not data:
                break

            try:
                char = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            command_buffer += char

            if "\r" in char or "\n" in char:
                command = command_buffer.strip()
                command_buffer = ""

                if not command:
                    channel.send("\r\n" + FAKE_PROMPT)
                    continue

                if command.lower() in ("exit", "logout", "quit"):
                    channel.send("\r\nlogout\r\n")
                    break

                dangerous = await log_command(session_id, client_ip, command)

                response = FAKE_RESPONSES.get(
                    command,
                    DEFAULT_RESPONSE.format(cmd=command.split()[0])
                )

                if dangerous:
                    await check_dangerous_command(client_ip, command, session_id)
                    print(f"[!] TEHLIKELI KOMUT [{client_ip}]: {command}")

                channel.send(f"\r\n{response}\r\n{FAKE_PROMPT}")

            else:
                command_buffer += char
                channel.send(char)

    except Exception as e:
        print(f"[SSH] Hata ({client_ip}): {e}")

    finally:
        if transport:
            transport.close()
        client_socket.close()
        await close_connection(session_id)
        print(f"[SSH] Baglanti kapandi: {client_ip}")


async def start_ssh_server():
    await init_db()

    try:
        host_key = paramiko.RSAKey(filename=HOST_KEY_PATH)
        print(f"[SSH] Host key yuklendi")
    except FileNotFoundError:
        print(f"[HATA] {HOST_KEY_PATH} bulunamadi!")
        return

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, True)
    server_socket.bind(("0.0.0.0", PORT))
    server_socket.listen(100)
    server_socket.setblocking(False)

    print(f"[SSH] Honeypot dinleniyor --> 0.0.0.0:{PORT}")
    print("[SSH] Durdurmak icin Ctrl+C\n")

    loop = asyncio.get_event_loop()

    while True:
        try:
            client_sock, (client_ip, client_port) = await loop.sock_accept(server_socket)
            asyncio.create_task(
                handle_connection(client_sock, client_ip, client_port, host_key)
            )
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"[SSH] Hata: {e}")

    server_socket.close()
    print("[SSH] Sunucu durduruldu.")


if __name__ == "__main__":
    asyncio.run(start_ssh_server())
