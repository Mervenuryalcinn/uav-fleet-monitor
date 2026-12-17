# ADR-0004: Kimlik doğrulama ve yetkilendirme

**Durum:** Kabul edildi
**Tarih:** 2026-12

## Bağlam

Panel araçlara komut gönderebiliyor ve sunucunun ağından istek atan teşhis araçları içeriyor. Herkesin her şeyi yapabilmesi kabul edilemez. Ayrıca "kim, ne zaman, neyi yaptı" sorusu yanıtlanabilmeli.

## Kararlar

| Konu | Karar | Neden |
|---|---|---|
| Oturum | JWT (HS256), Authorization başlığında, 8 saat | Durumsuz; birden çok API kopyası aynı sırla doğrular |
| Parola saklama | PBKDF2-HMAC-SHA256, 200.000 tur, kullanıcı başına tuz | Standart kütüphane; ek bağımlılık yok |
| Roller | `operator` (komut, teşhis, kayıtlar), `viewer` (yalnızca izleme) | En az yetki ilkesi |
| WebSocket ve `<img>` | 60 sn'lik, tek kaynağa kısıtlı bilet (`scope`) | Başlık gönderemezler; uzun ömürlü belirteç URL'ye ve loglara düşmez |
| Kaba kuvvet | IP+kullanıcı başına 60 sn'de 5 hatalı deneme, sonra 429 | Uygulama katmanı; nginx `limit_req` ikinci katman |
| Kullanıcı adı sızıntısı | Kullanıcı yoksa da parola özeti hesaplanır, aynı hata mesajı | Yanıt süresinden ve metinden "bu kullanıcı var mı" anlaşılmasın |
| Denetim kaydı | Giriş (başarılı/başarısız), görev, üsse dönüş, kamera açma, teşhis testleri | İzlenebilirlik |
| IP adresi | `X-Forwarded-For` yalnızca `TRUST_PROXY=true` iken | Aksi halde istemci başlık yazarak sınırlayıcıyı atlatır |
| SSRF | Teşhis uç noktaları yalnızca operatöre açık, kayda geçer, `DIAGNOSTICS_ENABLED=false` ile kapanır | Sunucu adına iç ağa istek atabilir |

## Sonuçlar

- JWT iptal edilemez (süresi dolana kadar geçerli). Gerekirse: kısa ömürlü erişim + yenileme belirteci, ya da Redis'te iptal listesi.
- Belirteç `localStorage`'da. XSS'e karşı daha güvenli seçenek `HttpOnly` çerez + CSRF koruması; ileride değerlendirilecek.
- Kurumsal ortamda kullanıcılar LDAP/Active Directory'den gelmeli; `User` tablosu bunun için tek giriş noktası.
