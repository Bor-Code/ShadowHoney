import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import aiosqlite

DB_PATH = Path(__file__).parent.parent / "db" / "honeypot.db"

app = FastAPI(title="Honeypot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def query(sql, params=()):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


@app.get("/api/stats")
async def get_stats():
    """Genel istatistikler"""
    connections = await query("SELECT COUNT(*) as count FROM connections")
    credentials = await query("SELECT COUNT(*) as count FROM credentials")
    commands = await query("SELECT COUNT(*) as count FROM commands")
    alerts = await query("SELECT COUNT(*) as count FROM alerts")
    dangerous = await query("SELECT COUNT(*) as count FROM commands WHERE is_dangerous = 1")

    return {
        "total_connections": connections[0]["count"],
        "total_credentials": credentials[0]["count"],
        "total_commands": commands[0]["count"],
        "total_alerts": alerts[0]["count"],
        "dangerous_commands": dangerous[0]["count"],
    }


@app.get("/api/connections")
async def get_connections(limit: int = 50):
    """Son bağlantılar"""
    return await query(
        "SELECT * FROM connections ORDER BY started_at DESC LIMIT ?",
        (limit,)
    )


@app.get("/api/top-passwords")
async def get_top_passwords(limit: int = 20):
    """En çok denenen şifreler"""
    return await query(
        """SELECT password, COUNT(*) as count
           FROM credentials
           WHERE password IS NOT NULL
           GROUP BY password
           ORDER BY count DESC
           LIMIT ?""",
        (limit,)
    )


@app.get("/api/top-usernames")
async def get_top_usernames(limit: int = 20):
    """En çok denenen kullanıcı adları"""
    return await query(
        """SELECT username, COUNT(*) as count
           FROM credentials
           WHERE username IS NOT NULL
           GROUP BY username
           ORDER BY count DESC
           LIMIT ?""",
        (limit,)
    )


@app.get("/api/countries")
async def get_countries():
    """Ülke bazlı saldırı dağılımı"""
    return await query(
        """SELECT country, COUNT(*) as count
           FROM connections
           WHERE country IS NOT NULL AND country != 'Unknown' AND country != 'Local'
           GROUP BY country
           ORDER BY count DESC
           LIMIT 20"""
    )

@app.get("/api/top-ips")
async def get_top_ips(limit: int = 20):
    """En aktif saldırgan IP'leri"""
    return await query(
        """SELECT src_ip, COUNT(*) as count,
           MIN(started_at) as first_seen,
           MAX(started_at) as last_seen
           FROM connections
           GROUP BY src_ip
           ORDER BY count DESC
           LIMIT ?""",
        (limit,)
    )


@app.get("/api/top-paths")
async def get_top_paths(limit: int = 20):
    """En çok taranan HTTP path'leri"""
    return await query(
        """SELECT path, method, COUNT(*) as count
           FROM http_requests
           GROUP BY path, method
           ORDER BY count DESC
           LIMIT ?""",
        (limit,)
    )


@app.get("/api/dangerous-commands")
async def get_dangerous_commands(limit: int = 50):
    """Tehlikeli komutlar"""
    return await query(
        """SELECT src_ip, command, executed_at
           FROM commands
           WHERE is_dangerous = 1
           ORDER BY executed_at DESC
           LIMIT ?""",
        (limit,)
    )


@app.get("/api/map-points")
async def get_map_points():
    """Harita icin koordinatlar"""
    return await query(
        """SELECT src_ip, country, lat, lon, COUNT(*) as count
           FROM connections
           WHERE lat IS NOT NULL
           GROUP BY src_ip
           ORDER BY count DESC
           LIMIT 100"""
    )

@app.get("/api/hourly")
async def get_hourly():
    """Saat bazlı saldırı yoğunluğu"""
    return await query(
        """SELECT strftime('%H:00', started_at) as hour,
           COUNT(*) as count
           FROM connections
           GROUP BY hour
           ORDER BY hour"""
    )


@app.get("/api/alerts")
async def get_alerts(limit: int = 50):
    """Son alarmlar"""
    return await query(
        """SELECT * FROM alerts
           ORDER BY created_at DESC
           LIMIT ?""",
        (limit,)
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)
