"""
geoip.py — IP adresinden ülke, şehir, ISP bilgisi çeker.
ip-api.com kullanır — ücretsiz, kayıt gerektirmez.
Sonuçları cache'ler — aynı IP için tekrar istek atmaz.
"""

import asyncio
import json
import urllib.request
from datetime import datetime, timezone

# Cache — aynı IP'yi tekrar sorgulamayalım
# {ip: {country, city, isp, lat, lon}}
_cache = {}


async def get_ip_info(ip: str) -> dict:
    """
    Verilen IP için konum bilgisi döndürür.
    Önce cache'e bakar, yoksa API'ye sorar.
    """

    # Localhost ve özel ağ IP'leri için sorgulama
    if ip in ("127.0.0.1", "localhost") or ip.startswith("192.168.") or ip.startswith("10."):
        return {
            "country": "Local",
            "country_code": "LO",
            "city": "localhost",
            "isp": "Local Network",
            "lat": 0.0,
            "lon": 0.0,
        }

    # Cache'de var mı?
    if ip in _cache:
        return _cache[ip]

    # API'ye sor
    try:
        url = f"http://ip-api.com/json/{ip}?fields=status,country,countryCode,city,isp,lat,lon"

        # urllib ile senkron istek — executor'da çalıştırıyoruz ki asyncio bloklanmasın
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: urllib.request.urlopen(url, timeout=5).read()
        )

        data = json.loads(response)

        if data.get("status") == "success":
            result = {
                "country": data.get("country", "Unknown"),
                "country_code": data.get("countryCode", "??"),
                "city": data.get("city", "Unknown"),
                "isp": data.get("isp", "Unknown"),
                "lat": data.get("lat", 0.0),
                "lon": data.get("lon", 0.0),
            }
        else:
            result = {
                "country": "Unknown",
                "country_code": "??",
                "city": "Unknown",
                "isp": "Unknown",
                "lat": 0.0,
                "lon": 0.0,
            }

        # Cache'e kaydet
        _cache[ip] = result
        return result

    except Exception as e:
        print(f"[GeoIP] Hata ({ip}): {e}")
        return {
            "country": "Unknown",
            "country_code": "??",
            "city": "Unknown",
            "isp": "Unknown",
            "lat": 0.0,
            "lon": 0.0,
        }


async def _test():
    ips = ["8.8.8.8", "1.1.1.1", "185.220.101.1", "127.0.0.1"]
    for ip in ips:
        info = await get_ip_info(ip)
        print(f"{ip:20} → {info['country']:15} {info['city']:15} {info['isp']}")


if __name__ == "__main__":
    asyncio.run(_test())
