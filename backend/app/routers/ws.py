"""Gerçek zamanlı telemetri WebSocket'i.

Bağlanmak için önce `POST /api/auth/ticket {"scope":"ws"}` ile 60 sn geçerli
bilet alınır: `/ws/telemetry?ticket=...`. Bilet yoksa ya da geçersizse
bağlantı el sıkışmada reddedilir (HTTP 403).

Bağlanınca anlık filo durumu gönderilir, ardından her tikte `telemetry`,
oluştukça `event` mesajları akar. İstemci {"type":"ping","t":..} gönderirse
sunucu aynı t ile "pong" döner (gidiş-dönüş gecikmesi ölçümü).
"""
import asyncio
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..deps import verify_ticket
from ..metrics import WS_CLIENTS

router = APIRouter()
log = logging.getLogger("fleet.ws")


@router.websocket("/ws/telemetry")
async def telemetry_ws(ws: WebSocket):
    user = verify_ticket(ws.query_params.get("ticket"), "ws")
    if user is None:
        await ws.close(code=4401)
        return
    bus = ws.app.state.bus
    await ws.accept()
    client = f"{ws.client.host}:{ws.client.port}" if ws.client else "?"
    sub = await bus.subscribe("telemetry", "events")
    WS_CLIENTS.set(bus.subscriber_count)
    log.info("WS bağlandı: %s (%s), toplam %d", client, user.username, bus.subscriber_count)

    snap = await bus.get_snapshot()
    await ws.send_json({
        "type": "telemetry",
        "ts": datetime.now(UTC).isoformat(),
        "vehicles": snap["vehicles"],
    })

    async def sender():
        while True:
            await ws.send_json(await sub.get())

    async def receiver():
        while True:
            msg = await ws.receive_json()
            if isinstance(msg, dict) and msg.get("type") == "ping":
                await ws.send_json({"type": "pong", "t": msg.get("t")})

    tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            exc = t.exception()
            if exc and not isinstance(exc, WebSocketDisconnect):
                log.warning("WS hatası (%s): %r", client, exc)
    finally:
        for t in tasks:
            t.cancel()
        sub.close()
        WS_CLIENTS.set(bus.subscriber_count)
        log.info("WS ayrıldı: %s", client)
