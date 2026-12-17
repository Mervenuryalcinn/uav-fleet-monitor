"""Ağ teşhis uç noktaları: TCP port, DNS çözümleme ve HTTP kontrolü.

Sahada "servis neden erişilemiyor?" sorusunun ilk adımları:
  1) İsim çözülüyor mu?  (DNS)
  2) Port açık mı?       (TCP connect)
  3) Uygulama yanıt veriyor mu? (HTTP)

Güvenlik: Bu araçlar sunucunun ağından istek attığı için SSRF'e açıktır.
Bu yüzden yalnızca operatör rolü kullanabilir, her çağrı denetim kaydına
yazılır ve DIAGNOSTICS_ENABLED=false ile tamamen kapatılabilir.
"""
import asyncio
import socket
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from ..config import settings
from ..deps import audit, client_ip, require_operator
from ..schemas import CheckResult, DnsCheckIn, HttpCheckIn, TcpCheckIn
from ..security import Principal

router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


async def _guard(kind: str, target: str, request: Request, user: Principal) -> None:
    if not settings.diagnostics_enabled:
        raise HTTPException(403, "Teşhis araçları bu ortamda kapalı.")
    await asyncio.to_thread(audit, user.username, f"diag_{kind}", target, client_ip(request))


@router.post("/tcp", response_model=CheckResult)
async def tcp_check(body: TcpCheckIn, request: Request, user: Principal = Depends(require_operator)):
    await _guard("tcp", f"{body.host}:{body.port}", request, user)
    t0 = time.perf_counter()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(body.host, body.port), body.timeout_s)
        writer.close()
        await writer.wait_closed()
        ms = (time.perf_counter() - t0) * 1000
        return CheckResult(ok=True, latency_ms=round(ms, 1), detail=f"{body.host}:{body.port} açık")
    except TimeoutError:
        return CheckResult(ok=False, detail=f"{body.timeout_s:.0f} sn içinde yanıt yok (filtrelenmiş olabilir)")
    except ConnectionRefusedError:
        return CheckResult(ok=False, detail=f"{body.host}:{body.port} bağlantıyı reddetti (port kapalı)")
    except socket.gaierror:
        return CheckResult(ok=False, detail=f"{body.host} çözümlenemedi (DNS)")
    except OSError as e:
        return CheckResult(ok=False, detail=f"Ağ hatası: {e.strerror or e}")


@router.post("/dns", response_model=CheckResult)
async def dns_check(body: DnsCheckIn, request: Request, user: Principal = Depends(require_operator)):
    await _guard("dns", body.hostname, request, user)
    loop = asyncio.get_running_loop()
    t0 = time.perf_counter()
    try:
        infos = await asyncio.wait_for(loop.getaddrinfo(body.hostname, None), 5)
    except (TimeoutError, socket.gaierror):
        return CheckResult(ok=False, detail=f"{body.hostname} için kayıt bulunamadı")
    ms = (time.perf_counter() - t0) * 1000
    addrs = sorted({i[4][0] for i in infos})
    return CheckResult(ok=True, latency_ms=round(ms, 1), detail=f"{len(addrs)} adres bulundu", data=addrs)


@router.post("/http", response_model=CheckResult)
async def http_check(body: HttpCheckIn, request: Request, user: Principal = Depends(require_operator)):
    await _guard("http", body.url, request, user)
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=body.timeout_s, follow_redirects=False) as client:
            r = await client.get(body.url)
    except httpx.TimeoutException:
        return CheckResult(ok=False, detail=f"{body.timeout_s:.0f} sn içinde yanıt yok")
    except httpx.HTTPError as e:
        return CheckResult(ok=False, detail=f"İstek başarısız: {type(e).__name__}")
    ms = (time.perf_counter() - t0) * 1000
    return CheckResult(
        ok=r.status_code < 400,
        latency_ms=round(ms, 1),
        detail=f"HTTP {r.status_code}",
        data={"server": r.headers.get("server"), "content_type": r.headers.get("content-type")},
    )
