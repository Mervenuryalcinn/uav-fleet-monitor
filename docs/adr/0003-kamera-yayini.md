# ADR-0003: Kamera yayını için MJPEG

**Durum:** Kabul edildi
**Tarih:** 2026-12

## Bağlam

Operatör seçili aracın kamera görüntüsünü panelde görmeli. Kapalı ağda çalışmalı, tarayıcı eklentisi gerektirmemeli. Kaynak şimdilik simülasyon; ileride gerçek kamera (genelde RTSP) gelecek.

## Seçenekler

| | MJPEG (HTTP) | HLS | WebRTC |
|---|---|---|---|
| Gecikme | ~100–200 ms | 2–10 sn | < 300 ms |
| Bant genişliği | Yüksek (her kare tam JPEG) | Düşük (H.264) | Düşük |
| Tarayıcı tarafı | Tek `<img>` etiketi | hls.js | Sinyalleşme, STUN/TURN |
| Sunucu tarafı | Tek uç nokta | Segmentleyici (ffmpeg) | Medya sunucusu |
| Kimlik doğrulama | URL bileti | URL bileti / çerez | Sinyalleşmede |

## Karar

**MJPEG.** Operasyonel izlemede düşük gecikme bant genişliğinden önemli; az sayıda izleyici için kurulumu en basit seçenek.

- Yayın, `camera:<araç-id>` kapsamlı 60 sn'lik biletle açılır. Bilet başka araç için geçersizdir.
- Eşzamanlı yayın sayısı sınırlıdır (`CAMERA_MAX_STREAMS`, varsayılan 4). Aşılırsa 503 ve `Retry-After` döner. Kare üretimi CPU harcadığı için bu bir kaynak koruma önlemi.
- İstemci bağlantıyı kapatınca üretim durur, sayaç düşer (`fleet_camera_streams` metriği).
- nginx'te bu yol için `proxy_buffering off`: tamponlama akışı dondurur.

## Sonuçlar

- Çok izleyici veya düşük bant genişliği gerekirse: kamera RTSP → MediaMTX gibi bir medya sunucusu → tarayıcıya WebRTC/HLS. Arayüzde yalnızca `CameraView` bileşeni değişir.
