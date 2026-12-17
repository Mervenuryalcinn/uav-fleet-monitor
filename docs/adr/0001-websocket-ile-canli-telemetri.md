# ADR-0001: Canlı telemetri için WebSocket

**Durum:** Kabul edildi
**Tarih:** 2026-12

## Bağlam

Panel, 5–50 aracın konum, batarya ve bağlantı bilgisini saniyede bir göstermeli. Operatör bir olayı (düşük batarya, bağlantı kaybı) gecikmeden görmeli. Sistem kapalı ağda, tek sunucuda çalışabilmeli.

## Seçenekler

### A: REST ile periyodik sorgulama (polling)
| Boyut | Değerlendirme |
|---|---|
| Karmaşıklık | Düşük |
| Gecikme | Sorgu aralığı kadar (1 sn aralıkta ortalama 0,5 sn) |
| Sunucu yükü | Her istemci her saniye tam istek: başlıklar, bağlantı kurulumu |
| Olay iletimi | Olaylar bir sonraki sorguya kadar bekler |

### B: Server-Sent Events (SSE)
| Boyut | Değerlendirme |
|---|---|
| Karmaşıklık | Düşük |
| Gecikme | Anlık |
| Yön | Yalnızca sunucudan istemciye |
| Not | Ping/pong gibi istemci mesajları için ayrı REST çağrısı gerekir |

### C: WebSocket
| Boyut | Değerlendirme |
|---|---|
| Karmaşıklık | Orta (yeniden bağlanma, geri basınç düşünülmeli) |
| Gecikme | Anlık |
| Yön | Çift yönlü: gecikme ölçümü ve ileride komut kanalı |
| Altyapı | Ters vekilde `Upgrade` başlığı ayarı gerekir (nginx.conf) |

## Karar

**C: WebSocket.** Komutlar (görev, üsse dönüş) doğrulama ve kayıt gerektirdiği için REST'te kalır; akış verisi WebSocket'ten gelir.

## Sonuçlar

- Kolaylaşan: anlık olay iletimi, istemci başına tek kalıcı bağlantı, RTT ölçümü.
- Zorlaşan: istemci tarafında yeniden bağlanma (üstel geri çekilme ile çözüldü), yavaş istemcilere karşı geri basınç (sınırlı kuyruk + en eskiyi at ile çözüldü).
- Tekrar bakılacak: 50+ istemcide mesajları delta olarak (yalnızca değişen alanlar) göndermek.
