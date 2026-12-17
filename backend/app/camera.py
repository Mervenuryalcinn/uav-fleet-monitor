"""Simüle edilmiş araç kamerası (termal, "white-hot" görünüm).

Her araç için tohumlu (deterministik) bir arazi dokusu üretilir. Her karede
aracın konumuna göre bu dokudan bir pencere kesilir, aracın yönü yukarı
gelecek şekilde döndürülür ve üzerine HUD (irtifa, hız, yön, koordinat,
zaman damgası) çizilir. Çıktı JPEG'dir; API bunu MJPEG akışı olarak sunar.

Gerçek sistemde bu katmanın yerini kameradan gelen RTSP akışı ve bir
medya sunucusu (ör. HLS/WebRTC'ye çeviren) alır; arayüz tarafı değişmez.
"""
from __future__ import annotations

import io
import math
import random
import threading
import zlib
from datetime import UTC, datetime

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

TILE = 1024            # arazi dokusu kenarı (px), dünyada tekrar eder
PX_PER_KM = 40.0       # ölçek
W, H = 640, 360        # çıktı boyutu
CUT = 760              # döndürmeden önce kesilen kare (köşegeni kapsar)
KM_PER_DEG = 111.32


def _noise(rnd: random.Random, size: int) -> Image.Image:
    return Image.frombytes("L", (size, size), rnd.randbytes(size * size))


def make_terrain(seed: int) -> Image.Image:
    rnd = random.Random(seed)
    img = _noise(rnd, 8).resize((TILE, TILE), Image.BICUBIC)
    for size, alpha in ((32, 0.35), (128, 0.2), (512, 0.08)):
        img = Image.blend(img, _noise(rnd, size).resize((TILE, TILE), Image.BICUBIC), alpha)
    img = ImageOps.autocontrast(img, cutoff=1)
    img = img.point(lambda v: int(40 + v * 0.55))  # ılık zemin, düşük kontrast

    d = ImageDraw.Draw(img)
    # Yollar: serin (koyu) çizgiler
    for _ in range(7):
        pts = [(rnd.randrange(TILE), rnd.randrange(TILE))]
        for _ in range(5):
            x, y = pts[-1]
            pts.append((x + rnd.randint(-260, 260), y + rnd.randint(-260, 260)))
        d.line(pts, fill=28, width=rnd.choice((3, 4, 6)), joint="curve")
    # Yapılar: sıcak (parlak) kümeler
    for _ in range(26):
        cx, cy = rnd.randrange(TILE), rnd.randrange(TILE)
        for _ in range(rnd.randint(3, 12)):
            x, y = cx + rnd.randint(-40, 40), cy + rnd.randint(-40, 40)
            s = rnd.randint(4, 11)
            d.rectangle((x, y, x + s, y + s), fill=rnd.randint(185, 235))
    img = img.filter(ImageFilter.GaussianBlur(1.2))

    # Kenarlarda dikiş olmadan kırpabilmek için 2x2 döşenir
    tiled = Image.new("L", (TILE * 2, TILE * 2))
    for ox in (0, TILE):
        for oy in (0, TILE):
            tiled.paste(img, (ox, oy))
    return tiled


class CameraRenderer:
    def __init__(self, base_lat: float, base_lon: float) -> None:
        self.base_lat = base_lat
        self.base_lon = base_lon
        self._terrain: dict[str, Image.Image] = {}
        self._lock = threading.Lock()
        rnd = random.Random(7)
        self._grain = [_noise(rnd, W // 2).resize((W, W), Image.NEAREST).crop((0, 0, W, H)) for _ in range(4)]
        self._frame_no = 0
        try:
            self._font = ImageFont.load_default(size=15)
            self._font_big = ImageFont.load_default(size=20)
        except TypeError:  # eski Pillow
            self._font = self._font_big = ImageFont.load_default()

    def _terrain_for(self, vehicle_id: str) -> Image.Image:
        with self._lock:
            if vehicle_id not in self._terrain:
                self._terrain[vehicle_id] = make_terrain(zlib.crc32(vehicle_id.encode()))
            return self._terrain[vehicle_id]

    def render(self, v: dict) -> bytes:
        terrain = self._terrain_for(v["id"])
        kx = KM_PER_DEG * math.cos(math.radians(self.base_lat))
        px = ((v["lon"] - self.base_lon) * kx * PX_PER_KM) % TILE
        py = (-(v["lat"] - self.base_lat) * KM_PER_DEG * PX_PER_KM) % TILE
        x0 = int(px + TILE / 2 - CUT / 2)
        y0 = int(py + TILE / 2 - CUT / 2)
        view = terrain.crop((x0, y0, x0 + CUT, y0 + CUT))
        # Kuzey yukarı olan görüntüyü, aracın burnu yukarı gelecek şekilde çevir
        view = view.rotate(v["heading_deg"], resample=Image.BILINEAR)
        left, top = (CUT - W) // 2, (CUT - H) // 2
        frame = view.crop((left, top, left + W, top + H))

        self._frame_no += 1
        frame = Image.blend(frame, self._grain[self._frame_no % len(self._grain)], 0.07)
        frame = frame.convert("RGB")
        self._hud(frame, v)

        buf = io.BytesIO()
        frame.save(buf, format="JPEG", quality=72)
        return buf.getvalue()

    def _hud(self, img: Image.Image, v: dict) -> None:
        d = ImageDraw.Draw(img)
        hud = (210, 240, 220)
        amber = (242, 165, 65)
        cx, cy = W // 2, H // 2
        f, fb = self._font, self._font_big

        # Nişangah
        gap, arm = 10, 26
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            d.line((cx + dx * gap, cy + dy * gap, cx + dx * (gap + arm), cy + dy * (gap + arm)), fill=hud, width=2)
        # Köşe çerçeveleri
        m, L = 18, 28
        for sx, sy in ((m, m), (W - m, m), (m, H - m), (W - m, H - m)):
            hx = L if sx < cx else -L
            vy = L if sy < cy else -L
            d.line((sx, sy, sx + hx, sy), fill=hud, width=2)
            d.line((sx, sy, sx, sy + vy), fill=hud, width=2)

        name = v["id"].replace("-", " ")
        d.text((m + 10, m + 8), f"{name}  EO/IR  WHITE-HOT", font=f, fill=hud)
        if self._frame_no % 10 < 6:
            d.ellipse((W - m - 74, m + 11, W - m - 64, m + 21), fill=(232, 96, 74))
        d.text((W - m - 58, m + 8), "SIM", font=f, fill=hud)

        d.text((cx, m + 8), f"HDG {round(v['heading_deg']) % 360:03d}", font=fb, fill=amber, anchor="mt")
        d.text((m + 10, cy), f"ALT\n{round(v['alt_m']):>5} m", font=fb, fill=hud, anchor="lm")
        d.text((W - m - 10, cy), f"SPD\n{round(v['speed_kmh']):>4} km/h", font=fb, fill=hud, anchor="rm", align="right")

        ts = datetime.now(UTC).strftime("%H:%M:%S UTC")
        d.text((m + 10, H - m - 8), f"{v['lat']:.5f}N  {v['lon']:.5f}E", font=f, fill=hud, anchor="ls")
        d.text((W - m - 10, H - m - 8), ts, font=f, fill=hud, anchor="rs")
        bat = v["battery_pct"]
        d.text((cx, H - m - 8), f"BAT {bat:.0f}%   LINK {v['link_quality']:.0f}%", font=f,
               fill=amber if bat < 25 else hud, anchor="ms")
