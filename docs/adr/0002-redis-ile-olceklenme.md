# ADR-0002: Mesaj katmanı ve simülatörün ayrı servise alınması

**Durum:** Kabul edildi
**Tarih:** 2026-12

## Bağlam

İlk sürümde simülatör, yayın ve API aynı süreçteydi. API'yi iki kopyaya çıkarmak isteyince iki sorun çıktı:

1. Her kopya kendi simülatörünü çalıştırır, haritada iki farklı filo görünür.
2. Kopya A'ya gelen "görev gönder" komutu, kopya B'deki simülatöre ulaşmaz.

## Seçenekler

| | Süreç içi kuyruk | Redis Pub/Sub | Kafka / RabbitMQ |
|---|---|---|---|
| Ek servis | Yok | 1 (hafif) | 1+ (ağır) |
| Çok kopya | Hayır | Evet | Evet |
| Kalıcılık / yeniden oynatma | Yok | Yok | Var |
| Gecikme | µs | < 1 ms (yerel ağ) | ms |
| Bu ölçek için | Geliştirmede yeterli | Uygun | Aşırı |

## Karar

Aynı arayüzü (`publish`, `subscribe`, `set_snapshot`, `get_snapshot`) sunan iki uygulama: `InMemoryBus` ve `RedisBus`. `REDIS_URL` doluysa Redis kullanılır.

- Simülatör tek kopya `worker` servisi olur; API kopyaları `SIMULATOR_ENABLED=false` ile çalışır.
- Komutlar `fleet:commands` kanalından worker'a gider; telemetri ve olaylar `fleet:telemetry` ve `fleet:events` kanallarından tüm API kopyalarına dağılır.
- Son filo durumu `fleet:snapshot` anahtarında 30 sn ömürle tutulur. REST uç noktaları buradan okur. Anahtar 5 sn'den eskiyse `/api/system/status` `ready=false` döner (worker düşmüş demektir).
- Her süreç Redis'e tek pub/sub bağlantısı açar, mesajları kendi içindeki WebSocket istemcilerine dağıtır. 100 istemci 100 Redis bağlantısı demek değildir.

## Sonuçlar

- Kolaylaşan: API yatay ölçeklenir (`deploy.replicas: 2`); worker yeniden başlasa API ayakta kalır.
- Zorlaşan: görev komutu artık asenkron. API `202 Accepted` döner; sonuç `MISSION_STARTED` olayıyla gelir.
- Bilinen sınırlar:
  - Pub/Sub "en fazla bir kez" iletir: worker o an kapalıysa komut kaybolur. Komut kaybı kabul edilemezse Redis Streams'e geçilir (tüketici grubu + onay).
  - Giriş deneme sınırlayıcı kopya başına bellektedir; nginx `limit_req` ikinci katman olarak bunu kapatır. Tam çözüm: sayaçları Redis'te tutmak.
  - Açılışta iki kopya aynı anda kullanıcı eklemeye çalışınca benzersizlik hatası alınıyordu (testte yakalandı). Her kayıt ayrı işlemde eklenip `IntegrityError` "zaten var" sayılarak çözüldü.
