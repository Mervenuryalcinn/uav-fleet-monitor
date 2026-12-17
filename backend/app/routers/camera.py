"""Araç kamerası: tek kare (JPEG) ve canlı yayın (MJPEG).

MJPEG seçildi çünkü <img> etiketiyle eklentisiz oynar ve gecikmesi düşüktür.
Bant genişliği HLS/WebRTC'den yüksektir; çok izleyicili gerçek kurulumda
bir medya sunucusu öne konur (bkz. docs/adr/0003).
"""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse

from ..camera import CameraRenderer
from ..config import settings
from ..deps import current_user, get_bus, verify_ticket
from ..metrics import CAMERA_STREAMS
from ..security import Principal
from .vehicles import find_vehicle

router = APIRouter(prefix="/api/vehicles", tags=["camera"])
log = logging.getLogger("fleet.camera")

_renderer: CameraRenderer | None = None
_active = 0
BOUNDARY = "frame"


def renderer() -> CameraRenderer:
    global _renderer
    if _renderer is None:
        _renderer = CameraRenderer(settings.base_lat, settings.base_lon)
    return _renderer


def active_streams() -> int:
    return _active


@router.get("/{vehicle_id}/camera.jpg", responses={200: {"content": {"image/jpeg": {}}}})
async def camera_frame(vehicle_id: str, bus=Depends(get_bus), _: Principal = Depends(current_user)):
    v = await find_vehicle(bus, vehicle_id)
    frame = await asyncio.to_thread(renderer().render, v)
    return Response(frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{vehicle_id}/camera.mjpg")
async def camera_stream(vehicle_id: str, request: Request, ticket: str | None = Query(None), bus=Depends(get_bus)):
    global _active
    user = verify_ticket(ticket, f"camera:{vehicle_id}")
    if user is None:
        raise HTTPException(401, "Geçersiz ya da süresi dolmuş kamera bileti.")
    await find_vehicle(bus, vehicle_id)
    if _active >= settings.camera_max_streams:
        raise HTTPException(503, "Eşzamanlı kamera yayını sınırına ulaşıldı. Başka bir yayını kapatıp tekrar dene.",
                            headers={"Retry-After": "5"})

    _active += 1
    CAMERA_STREAMS.set(_active)
    log.info("Kamera yayını açıldı: %s (%s), aktif=%d", vehicle_id, user.username, _active)
    period = 1.0 / settings.camera_fps

    async def frames():
        global _active
        try:
            while not await request.is_disconnected():
                try:
                    v = await find_vehicle(bus, vehicle_id)
                except HTTPException:
                    break
                jpg = await asyncio.to_thread(renderer().render, v)
                yield (
                    f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n".encode()
                    + jpg + b"\r\n"
                )
                await asyncio.sleep(period)
        finally:
            _active -= 1
            CAMERA_STREAMS.set(_active)
            log.info("Kamera yayını kapandı: %s, aktif=%d", vehicle_id, _active)

    return StreamingResponse(
        frames(),
        media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
