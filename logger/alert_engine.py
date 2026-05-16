import asyncio
import sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import urllib.request
import urllib.parse
import json

sys.path.append(str(Path(__file__).parent.parent))
from db.db_manager import log_alert

# ── Ayarlar ──────────────────────────────────
TELEGRAM_TOKEN = "8627507816:AAGjBmyLcjTqWvg-pyALdtTUeK3k1Z30G0s"
TELEGRAM_CHAT_ID = "7332579142"

# Eşikler
BRUTE_FORCE_LIMIT = 5     # 60 saniyede 5 bağlantı → alarm
NEW_IP_ALERT = True       # Daha önce görülmemiş IP → alarm

# IP başına bağlantı sayacı: {ip: [timestamp, ...]}
connection_tracker = defaultdict(list)
seen_ips = set()


# ── Telegram Mesaj Gönder ─────────────────────

def send_telegram(message: str):
    """Telegram'a mesaj gönderir. urllib kullanır, ekstra kütüphane gerekmez."""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        data = urllib.parse.urlencode({
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "HTML"
        }).encode()

        req = urllib.request.Request(url, data=data)
        urllib.request.urlopen(req, timeout=5)
        print(f"[ALERT] Telegram mesaji gonderildi")
    except Exception as e:
        print(f"[ALERT] Telegram hatasi: {e}")


# ── Alert Kontrolleri ─────────────────────────

async def check_brute_force(src_ip: str, protocol: str, session_id: str):
    """
    Aynı IP'den 60 saniye içinde 5+ bağlantı gelirse alarm tetikler.
    """
    now = datetime.now(timezone.utc).timestamp()

    # Bu IP'nin bağlantı zamanlarını kaydet
    connection_tracker[src_ip].append(now)

    # 60 saniyeden eski kayıtları temizle
    connection_tracker[src_ip] = [
        t for t in connection_tracker[src_ip]
        if now - t < 60
    ]

    count = len(connection_tracker[src_ip])

    if count >= BRUTE_FORCE_LIMIT:
        message = (
            f"🚨 <b>BRUTE FORCE ALGILANDI</b>\n\n"
            f"📍 IP: <code>{src_ip}</code>\n"
            f"🔌 Protokol: {protocol.upper()}\n"
            f"🔢 60sn içinde {count} bağlantı\n"
            f"🕐 {datetime.now().strftime('%H:%M:%S')}"
        )
        send_telegram(message)

        await log_alert(
            alert_type="brute_force",
            message=f"{src_ip} {protocol} üzerinde brute force: {count} bağlantı/60sn",
            severity="critical",
            src_ip=src_ip,
            session_id=session_id,
        )


async def check_new_ip(src_ip: str, protocol: str, session_id: str):
    """
    Daha önce hiç görülmemiş bir IP bağlanırsa bildirim gönderir.
    """
    if src_ip not in seen_ips:
        seen_ips.add(src_ip)

        message = (
            f"👁 <b>YENİ IP ALGILANDI</b>\n\n"
            f"📍 IP: <code>{src_ip}</code>\n"
            f"🔌 Protokol: {protocol.upper()}\n"
            f"🕐 {datetime.now().strftime('%H:%M:%S')}"
        )
        send_telegram(message)

        await log_alert(
            alert_type="new_ip",
            message=f"Yeni IP bağlandı: {src_ip} ({protocol})",
            severity="low",
            src_ip=src_ip,
            session_id=session_id,
        )


async def check_sensitive_path(src_ip: str, path: str, session_id: str):
    """
    Hassas path'lere erişim denemesi alarm tetikler.
    """
    sensitive = ["/.env", "/config.php", "/shell.php", "/backup.zip",
                 "/.git", "/wp-config.php", "/id_rsa"]

    if any(path.startswith(s) for s in sensitive):
        message = (
            f"⚠️ <b>HASSASİ PATH ERİŞİMİ</b>\n\n"
            f"📍 IP: <code>{src_ip}</code>\n"
            f"🔗 Path: <code>{path}</code>\n"
            f"🕐 {datetime.now().strftime('%H:%M:%S')}"
        )
        send_telegram(message)


async def check_dangerous_command(src_ip: str, command: str, session_id: str):
    """
    Tehlikeli komut çalıştırıldığında alarm tetikler.
    """
    message = (
        f"💀 <b>TEHLİKELİ KOMUT</b>\n\n"
        f"📍 IP: <code>{src_ip}</code>\n"
        f"⌨️ Komut: <code>{command}</code>\n"
        f"🕐 {datetime.now().strftime('%H:%M:%S')}"
    )
    send_telegram(message)

    await log_alert(
        alert_type="dangerous_command",
        message=f"{src_ip} tehlikeli komut çalıştırdı: {command}",
        severity="critical",
        src_ip=src_ip,
        session_id=session_id,
    )


# ── Test ─────────────────────────────────────

async def _test():
    print("Telegram test mesaji gonderiliyor...")
    send_telegram(
        "🍯 <b>HONEYPOT AKTİF</b>\n\n"
        "Sistem başarıyla başlatıldı.\n"
        "Saldırılar izleniyor..."
    )
    print("Test tamamlandi!")


if __name__ == "__main__":
    asyncio.run(_test())
