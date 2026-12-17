# Filo İzleme: Gerçek Zamanlı İHA Telemetri ve Görüntü Paneli

Simüle edilen bir İHA filosunu harita üzerinde canlı izleyen, araçlara rota görevi atayan, araç kamerasını yayınlayan ve sahadaki ağ sorunlarını teşhis etmeye yarayan bir web sistemi. Simülatör, API ve arayüz ayrı servisler halinde çalışır. Servisler Redis üzerinden haberleşir, API yatay olarak ölçeklenir.

**Python · FastAPI · WebSocket · Redis Pub/Sub · PostgreSQL · React · TypeScript · Leaflet · Docker · nginx · Prometheus · GitHub Actions**

![Filo İzleme ekranı](docs/ekran.png)

## Özellikler

| Alan | Ne yapıyor |
|---|---|
| Canlı harita | Araçlar yönlerine göre dönen işaretlerle saniyede bir güncellenir. Seçili aracın izi ve rotası çizilir. |
| Görev atama | Haritaya tıklayarak 20 noktaya kadar rota çizilir. Sunucu menzil dışı noktaları ve şarjdaki aracı reddeder. |
| Otonom davranış | Bataryası %25'in altına düşen araç üsse döner, şarj olur, devriyeye çıkar. Uzaklaştıkça veri bağı zayıflar. |
| Kamera | Seçili aracın termal görünümlü kamerası: HUD üzerinde irtifa, hız, yön, koordinat ve zaman bilgisi. MJPEG akışı. |
| Güvenlik | Giriş, operatör ve izleyici rolleri, denetim kaydı, kaba kuvvet koruması, kısa ömürlü yayın biletleri. |
| Ağ teşhis | DNS, TCP port ve HTTP kontrolü, sunucunun ağından. Yalnızca operatörler kullanabilir, her kullanım kayda geçer. |
| İzleme | Sağlık ve hazırlık uç noktaları, canlı log, Prometheus metrikleri. Yanıtın hangi API kopyasından geldiği görünür. |
| Kapalı ağ | Fontlar pakete gömülü, dış CDN yok. Harita karoları `VITE_TILE_URL` ile yerel sunucuya yönlendirilebilir. |

<img src="docs/kamera.jpg" alt="Simüle kamera görüntüsü" width="480">

## Mimari

```mermaid
flowchart LR
    B[Tarayıcı<br/>React + Leaflet] -->|HTTPS / WS| N[nginx<br/>statik + ters vekil<br/>istek sınırlama]
    N -->|round-robin| A1[API kopyası 1]
    N -->|round-robin| A2[API kopyası 2]
    A1 & A2 <-->|pub/sub + snapshot| R[(Redis)]
    W[Simülatör worker<br/>tek kopya] <-->|telemetry, events<br/>commands| R
    A1 & A2 --> P[(PostgreSQL)]
    W --> P
    M[Prometheus] -.->|/metrics| A1 & A2 & W
```

Bir görevin yolculuğu:

1. Operatör rotayı çizer. Arayüz `POST /api/vehicles/IHA-01/mission` gönderir. nginx isteği iki API kopyasından birine verir.
2. API rolü ve menzili doğrular, görevi veritabanına ve denetim kaydına yazar, `fleet:commands` kanalına yayınlar ve hemen `202 Accepted` döner.
3. Worker komutu alır, aracın durumunu değiştirir, `MISSION_STARTED` olayını `fleet:events` kanalına yayınlar.
4. Her iki API kopyası olayı alır ve kendi WebSocket istemcilerine iletir. Operatör, isteği hangi kopya almış olursa olsun olayı görür.

Tasarım kararları ve alternatifleri `docs/adr/` altında:

- [0001: Canlı telemetri için WebSocket](docs/adr/0001-websocket-ile-canli-telemetri.md)
- [0002: Redis ile mesaj katmanı ve simülatörün ayrılması](docs/adr/0002-redis-ile-olceklenme.md)
- [0003: Kamera yayını için MJPEG](docs/adr/0003-kamera-yayini.md)
- [0004: Kimlik doğrulama ve yetkilendirme](docs/adr/0004-kimlik-dogrulama.md)

### Öne çıkan mühendislik detayları

| Konu | Çözüm |
|---|---|
| Tek simülasyon kaynağı | Simülatör ayrı `worker` servisinde; API kopyaları komutları Redis'ten iletir |
| Yavaş istemci | Her abonenin kuyruğu sınırlı; dolunca en eski mesaj atılır, sayaç tutulur |
| Redis bağlantı sayısı | Süreç başına tek pub/sub bağlantısı, süreç içinde istemcilere dağıtım |
| Açılış yarışı | İki kopya aynı anda kullanıcı eklemeye çalışınca çıkan benzersizlik hatası yakalandı ve giderildi |
| Bayat veri | Snapshot 5 sn'den eskiyse hazırlık `false` olur (worker düşmüş) |
| Belirteç sızıntısı | WebSocket ve kamera için URL'de yalnızca 60 sn'lik, tek kaynaklı bilet taşınır |
| Kullanıcı adı tahmini | Kullanıcı yoksa da parola özeti hesaplanır; yanıt süresi ve mesaj aynı |
| IP taklidi | `X-Forwarded-For` yalnızca güvenilir vekil arkasında (`TRUST_PROXY`) okunur |
| Kaynak koruma | Eşzamanlı kamera yayını sınırlı, aşılırsa 503 ve `Retry-After` |
| Olay döngüsü | Veritabanı yazımları ve kare üretimi `asyncio.to_thread` ile ayrı thread'de |

## Çalıştırma

### Docker ile, tam kurulum (önerilen)

```bash
cp .env.example .env
docker compose up --build
```

Arayüz: http://localhost:8080. Ayağa kalkan servisler: PostgreSQL, Redis, simülatör worker, 2 API kopyası ve nginx.

Prometheus ile birlikte çalıştırmak için:

```bash
docker compose --profile monitoring up --build
```

Prometheus arayüzü: http://localhost:9090. Örnek sorgu: `rate(fleet_http_requests_total[1m])`.

### Yerel geliştirme (Docker'sız)

Bu modda Redis gerekmez: simülatör API ile aynı süreçte çalışır, veritabanı SQLite olur.

Backend (Python 3.11+):

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Frontend (Node 20+), ikinci bir terminalde:

```bash
cd frontend
npm install
npm run dev
```

Arayüz: http://localhost:5173. API belgeleri: http://localhost:8000/docs

### Demo hesapları

| Kullanıcı | Parola | Yetki |
|---|---|---|
| `operator` | `operator123` | Görev, üsse dönüş, ağ teşhis, log ve denetim kaydı |
| `izleyici` | `izleyici123` | Harita, kamera ve olayları izleme |

Hesaplar ilk açılışta `SEED_USERS` değişkeninden oluşturulur. Üretimde bunu ve `JWT_SECRET` değerini mutlaka değiştir.

## API

| Yöntem | Yol | Yetki | Açıklama |
|---|---|---|---|
| POST | `/api/auth/login` | herkes | Giriş, oturum belirteci döner |
| POST | `/api/auth/ticket` | giriş | `ws` ya da `camera:<id>` için 60 sn'lik bilet |
| GET | `/api/vehicles` | giriş | Tüm araçların anlık durumu |
| GET | `/api/vehicles/{id}/history` | giriş | Kayıtlı telemetri geçmişi |
| POST | `/api/vehicles/{id}/mission` | operatör | Rota görevi (202, asenkron) |
| POST | `/api/vehicles/{id}/rtl` | operatör | Üsse dönüş (202, asenkron) |
| GET | `/api/vehicles/{id}/camera.jpg` | giriş | Tek kamera karesi |
| GET | `/api/vehicles/{id}/camera.mjpg?ticket=` | bilet | Canlı kamera yayını |
| GET | `/api/events` | giriş | Olay geçmişi |
| POST | `/api/diagnostics/{dns,tcp,http}` | operatör | Ağ teşhis |
| GET | `/api/audit` | operatör | Denetim kaydı |
| GET | `/api/system/status` | giriş | Hazırlık ve metrikler |
| GET | `/api/system/logs` | operatör | Son log kayıtları |
| GET | `/api/health` | herkes | Liveness |
| GET | `/metrics` | iç ağ | Prometheus |
| WS | `/ws/telemetry?ticket=` | bilet | `telemetry`, `event`, `pong` mesajları |

## Testler

```bash
cd backend && pytest -q        # 30 test: API, yetki, kaba kuvvet, WebSocket, kamera, Redis, simülatör
cd frontend && npm run build   # tip kontrolü ve derleme
```

GitHub Actions her push'ta şunları çalıştırır:

- lint
- gerçek Redis servisiyle testler
- frontend derlemesi
- tüm Docker yığınını ayağa kaldırıp giriş yapan ve araç listesini doğrulayan duman testi

## Ortam değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./fleet.db` | SQLAlchemy bağlantı adresi |
| `REDIS_URL` | boş | Doluysa Redis mesaj katmanı (çok süreçli kurulum) |
| `SIMULATOR_ENABLED` | `true` | API süreci simülatörü kendisi mi çalıştırsın |
| `JWT_SECRET` | geliştirme değeri | Belirteç imzalama sırrı; üretimde değiştir |
| `JWT_TTL_MIN` | `480` | Oturum süresi (dakika) |
| `SEED_USERS` | demo hesapları | `kullanıcı:parola:rol`, virgülle ayrılır |
| `TRUST_PROXY` | `false` | `X-Forwarded-For` başlığına güvenilsin mi |
| `LOGIN_MAX_ATTEMPTS` | `5` | Pencere başına hatalı giriş hakkı |
| `CAMERA_FPS` / `CAMERA_MAX_STREAMS` | `8` / `4` | Kamera kare hızı ve eşzamanlı yayın sınırı |
| `DIAGNOSTICS_ENABLED` | `true` | Ağ teşhis uç noktaları |
| `VEHICLE_COUNT` / `SIM_SPEEDUP` | `5` / `10` | Araç sayısı ve zaman çarpanı |
| `VITE_TILE_URL` | CARTO koyu | Harita karo adresi (kapalı ağda yerel sunucu) |

## Proje yapısı

```
backend/app/
  main.py         API uygulaması, açılış (şema, kullanıcılar)
  worker.py       bağımsız simülatör servisi
  simulator.py    araç durum makinesi (saf mantık, I/O yok)
  runtime.py      simülasyon döngüsü, komut işleme, kalıcılık
  bus.py          InMemoryBus / RedisBus
  security.py     parola özeti, JWT, giriş sınırlayıcı
  camera.py       simüle termal kamera ve HUD
  metrics.py      Prometheus metrikleri
  routers/        auth, vehicles, camera, events, diagnostics, system, ws
frontend/src/
  auth.ts         oturum deposu
  useTelemetry.ts bilet + WebSocket, yeniden bağlanma, RTT
  components/     harita, filo, araç paneli, kamera, teşhis, sistem, giriş
ops/              Prometheus yapılandırması
docs/adr/         mimari karar kayıtları
```

## Yol haritası

- [ ] Komutlar için Redis Streams: worker kapalıyken komut kaybolmasın
- [ ] Gerçek kamera: RTSP → MediaMTX → WebRTC
- [ ] Yenileme belirteci ve `HttpOnly` çerez
- [ ] Cesium ile 3B görünüm ve irtifa profili
- [ ] Grafana panosu

## Lisans

MIT
