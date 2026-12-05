# Telegram + Humo Pay to'lov tizimi — Texnik spetsifikatsiya

> Versiya: 0.2 (loyiha) · Sana: 2026-11-27 · Holat: **Tasdiqlash kutilmoqda**
> Loyiha: House Shop (`d:\loyihalar\House__shop-main — копия`)
> O'zgarish (0.2): **§15** qo'shildi — `@PayHumobot` orqali integratsiya bo'yicha to'liq tahlil,
> talablar manifesti, hajm bahosi, qadamlar va sinov standartlari.

---

## 0. Xulosa (TL;DR)

- **"Humobot" nomli rasmiy merchant/developer API mavjud emas.** Humo — O'zbekiston milliy karta
  tizimi; uning rasmiy Telegram boti (`@humocardbot`) faqat **karta egasiga** balans/operatsiya
  bildirishnomalarini yuboradi, savdogar uchun to'lov API bermaydi.
- Shu sababli tizim **bildirishnoma-tahlil (notification-interception)** modelida quriladi:
  savdogarning shaxsiy Telegram akkaunti **userbot** (Telethon / MTProto) sifatida ulanadi,
  Humo bot yuborgan to'lov xabari ushlanadi, tahlil qilinadi va tegishli `Payment` yozuvi bilan
  solishtirilib **avtomatik tasdiqlanadi**.
- To'lov maqsadi: **obuna (subscription)** — mavjud `/payments/subscribe/` oqimini real to'lovga ulash.

---

## 1. Maqsad va qamrov

| # | Talab | Yechim |
|---|-------|--------|
| 1 | Xavfsizlik, ma'lumot himoyasi, ishonchli tranzaksiya | Imzo + idempotentlik + shifrlangan sessiya + audit log |
| 2 | Qulay, intuitiv, bir necha bosqichli interfeys | Telegram bot FSM (mahsulot → summa → usul → tasdiq → natija) |
| 3 | Avtomatik tekshirish/tasdiqlash + xato xabarlari | Parser + matcher + holat mashinasi + aniq xato matnlari |
| 4 | Real vaqt holat + foydalanuvchiga xabar | Webhook → bot `sendMessage` + Django Channels (web) |
| 5 | To'liq tranzaksiya tarixi + hisobotlar | `PaymentAuditLog` + filtr/pagination + CSV/Excel eksport |
| 6 | API kalit himoyasi, imzolash, anti-fraud | Env/secret, HMAC, unique-summa, limitlar, replay himoyasi |
| 7 | To'liq sinovlar (success + error holatlar) | Parser/matcher/state/API testlari (unit + integration) |

**Qamrovdan tashqari:** Payme/Click/Uzum rasmiy merchant integratsiyasi (kelajakda plagin sifatida
qo'shilishi mumkin — arxitektura `PaymentProvider` interfeysi orqali ochiq qoldiriladi).

---

## 2. Muhim texnik aniqlashtirish (chuqur tahlil)

### 2.1 Nega bot ID yetarli emas
Telegram **Bot API** bir botning boshqa bot yuborgan xabarlarini o'qishga ruxsat bermaydi
(bot-bot cheklovi). Shuning uchun `@humocardbot` yuboradigan xabarni ushlash uchun:

- **MTProto userbot** kerak: `Telethon` (yoki `Pyrogram`) + `api_id` + `api_hash` + **telefon login**.
- Bu **savdogarning o'z akkaunti** bo'lgani uchun qonuniy va odatiy yondashuv.

### 2.2 Sessiya xavfsizligi
- `StringSession` yoki `SQLite session` fayli — **shifrlanmagan holda saqlanmaydi**.
- Tavsiya: sessiya `Fernet` (yoki AES-GCM) bilan shifrlanib `PaymentProvider.credentials` ichida
  saqlanadi; kalit `SECRET_KEY`dan alohida env o'zgaruvchida (`TELEGRAM_SESSION_KEY`).
- Sessiya hech qachon logga chiqarilmaydi.

### 2.3 Xabar formatining noaniqligi (kritik risk)
Humo bot xabar matni **ochiq hujjatlashtirilmagan** va o'zgarishi mumkin. Shuning uchun:
- Parser **konfiguratsiya qilinadigan regex** to'plami bilan yoziladi (DB yoki env orqali).
- Parse qilinmagan xabarlar `status='unparsed'` sifatida saqlanadi → admin qo'lda ko'rib chiqadi.
- **Bizga real (niqoblangan) namunali xabar matni kerak** — busiz parser to'g'ri yozilmaydi.

---

## 3. Arxitektura

```
┌────────────────────────────┐        ┌──────────────────────────────┐
│  Mijoz Telegram akkaunti   │        │  Savdogar Telegram akkaunti  │
│  (bizning @HouseShop_bot)  │        │  (Humo bot bildirishnomalari) │
└─────────────┬──────────────┘        └──────────────┬───────────────┘
              │ Bot API (webhook)                    │ MTProto (userbot, Telethon)
              ▼                                      ▼
     ┌────────────────────┐               ┌────────────────────────┐
     │ apps/telegram_bot  │               │ apps/payments          │
     │  aiogram FSM       │◄─────────────►│  Parser + Matcher      │
     │  (ko'p bosqichli)  │  ichki API    │  State machine         │
     └────────────────────┘               │  Idempotency/Anti-fraud │
              ▲                           └───────────┬────────────┘
              │ sendMessage                           │ ORM
              │                                       ▼
     ┌────────┴────────┐                   ┌────────────────────────┐
     │ channels (web)  │                   │  PostgreSQL + Redis    │
     └─────────────────┘                   └────────────────────────┘
```

### 3.1 Komponentlar
| Komponent | Joy | Vazifa |
|-----------|-----|--------|
| `telegram_bot` (yangi app) | `apps/telegram_bot/` | aiogram bot, FSM, buyruqlar, real-time xabar |
| `payments` (kengaytirish) | `apps/payments/` | Parser, Matcher, State machine, audit |
| `userbot` listener | `apps/telegram_bot/management/commands/run_userbot.py` | Telethon tinglovchi (uzoq yashovchi jarayon) |
| `reconcile` job | `apps/payments/management/commands/reconcile_payments.py` | "Osilgan" to'lovlarni yopish |
| REST API | `apps/payments/views.py` | To'lov yaratish/holati/tarix |
| Admin panel | `apps/dashboard/` | Nazorat, hisobot, qo'lda tasdiq |

### 3.2 Ish rejimi (hosting)
- Userbot — **uzoq yashovchi process**; Vercel serverless'da ishlamaydi → Railway/VPS/Docker.
- Bot — webhook yoki polling (Railway'da polling soddaroq).
- Redis (bot FSM + Celery broker), PostgreSQL (prod).

---

## 4. Ma'lumotlar modeli (DB sxema)

### 4.1 `Payment` kengaytmalari
```python
class Payment(models.Model):
    # --- mavjud ---
    user = FK(User)
    property = FK(Property, null=True, blank=True)
    amount = DecimalField(max_digits=12, decimal_places=2)
    method = CharField(choices=...)          # 'humo_userbot' qo'shiladi
    status = CharField(choices=...)          # pastga qarang
    transaction_id = CharField(max_length=100, blank=True)
    # --- yangi ---
    provider = CharField(default='humo_userbot')   # kelajakda: payme/click/...
    provider_tx_id = CharField(max_length=128, blank=True, db_index=True)
    idempotency_key = CharField(max_length=64, unique=True)
    purpose = CharField(default='subscription')     # subscription / property / material
    subscription_plan = CharField(blank=True)       # monthly / yearly
    payload = JSONField(default=dict, blank=True)   # xabar/receipt snapshoti
    paid_at = DateTimeField(null=True, blank=True)
    expires_at = DateTimeField(null=True, blank=True)  # intent muddati
    matched_at = DateTimeField(null=True, blank=True)
```

### 4.2 Holatlar (state)
```python
STATUS_CHOICES = [
    ('created',   'Yaratildi'),      # intent yaratildi
    ('pending',   'Kutilmoqda'),     # to'lov kutilyapti
    ('processing','Tekshirilmoqda'), # bildirishnoma keldi, solishtirilyapti
    ('completed', 'Muvaffaqiyatli'),
    ('cancelled', 'Bekor qilingan'),
    ('failed',    'Xato'),
    ('expired',   'Muddati o\'tdi'),
    ('refunded',  'Qaytarilgan'),
]
```
O'tishlar:
```
created ─▶ pending ─▶ processing ─▶ completed
   │          │           │
   └──────────┴───────────┴─▶ cancelled / failed / expired
completed ─▶ refunded (faqat admin)
```

### 4.3 Yangi modellar
```python
class HumoNotification(models.Model):
    """Humo botdan tutilgan xom xabar (audit + idempotentlik + qayta ishlash)."""
    tg_message_id = BigIntegerField(unique=True)   # replay himoyasi
    chat_id = BigIntegerField()
    raw_text = TextField()
    parsed = JSONField(default=dict, blank=True)   # {amount, sender, tx_id, dt, ...}
    parse_status = CharField(default='pending')    # pending/parsed/unparsed/duplicate
    matched_payment = FK(Payment, null=True, blank=True, on_delete=SET_NULL)
    received_at = DateTimeField(auto_now_add=True)

class PaymentAuditLog(models.Model):
    """Har bir holat o'zgarishi (hisobot + tekshiruv)."""
    payment = FK(Payment, related_name='audit', on_delete=CASCADE)
    from_status = CharField(blank=True)
    to_status = CharField()
    actor = CharField(default='system')            # system/user/bot/admin
    note = TextField(blank=True)
    created_at = DateTimeField(auto_now_add=True)

class PaymentProviderConfig(models.Model):
    """Userbot sessiyasi va kalitlar (shifrlangan)."""
    name = CharField(unique=True)                  # 'humo_userbot'
    is_active = BooleanField(default=False)
    session_encrypted = TextField(blank=True)      # Fernet
    sender_bot_ids = JSONField(default=list)       # Humo bot(lar) id/username
    patterns = JSONField(default=dict)             # regex to'plami
    min_amount = DecimalField(...); max_amount = DecimalField(...)
    matcher_window_minutes = PositiveIntegerField(default=15)
```

---

## 5. To'lov oqimi (bir necha bosqichli)

### 5.1 Mijoz tomoni (Telegram bot FSM)
```
/start → Obuna (Oylik/Yillik) → To'lov usuli (Humo) → Unikal summa generatsiya
       → "Quyidagi kartaga AYNAN <summa> so'm o'tkazing" (karta + muddat)
       → [Kutilmoqda...]  (real-time holat)  → ✅ Tasdiqlandi / ❌ Xato
```
- **Unikal summa**: `50000 + N` (N = 1..999) — bir vaqtda faol intentlarni ajratish uchun.
  Faol intentlar orasida takrorlanmas `N` tanlanadi.
- Intent muddati: **15 daqiqa** (env bilan sozlanadi).

### 5.2 Tasdiqlash zanjiri (backend)
```
1. Userbot Humo bot xabarini ushlaydi  (Telethon events.NewMessage)
2. HumoNotification(tg_message_id UNIQUE) saqlanadi
       └─ allaqachon bor bo'lsa → duplicate, to'xtatiladi (replay himoyasi)
3. Parser: regex orqali amount / sender / tx_id / datetime ajratiladi
       └─ parse qilinmasa → parse_status='unparsed' (admin ko'rigi)
4. Matcher: faol (pending/processing) Payment'lar orasidan
       summa mos + vaqt oynasi ichida + hali ishlatilmagan intent topiladi
       └─ topilmasa → 'unmatched' (admin ko'rigi)
5. Atomic transaction: Payment.state → completed, paid_at, provider_tx_id
       + PaymentAuditLog qayd + idempotency_key band
6. Obuna faollashtiriladi (mavjud subscribe logikasi qayta ishlatiladi)
7. Mijoz botiga real-time xabar yuboriladi
```

### 5.3 Xato holatlari va xabarlar (3-talab)
| Holat | Sabab | Foydalanuvchiga xabar |
|-------|-------|----------------------|
| `expired` | 15 daqiqada to'lov kelmadi | "To'lov muddati o'tdi. Qaytadan urinib ko'ring." |
| `amount_mismatch` | Summa boshqacha | "Summa mos kelmadi. Iltimos AYNAN <summa> o'tkazing." |
| `unmatched` | Bildirishnoma topilmadi | "To'lov qabul qilindi, tekshirilmoqda..." |
| `failed` | Xabar/parser xatosi | "To'lovda xatolik. Qo'llab-quvvatlashga murojaat qiling." |
| `duplicate` | Takroriy xabar | (foydalanuvchiga ko'rsatilmaydi, log) |

---

## 6. Xavfsizlik (6-talab)

| Soha | Chora |
|------|------|
| API kalitlar | `.env` orqali; `.env` **repoga tushmaydi**; prod'da secret manager |
| Sessiya | `Fernet` bilan shifrlangan; `TELEGRAM_SESSION_KEY` alohida |
| Webhook imzo | `HMAC-SHA256` (`X-Signature`) + timestamp + replay oynasi (5 min) |
| Idempotentlik | `tg_message_id` UNIQUE + `Payment.idempotency_key` UNIQUE |
| Replay | Vaqt oynasi + bir marta ishlatiladigan intent |
| Anti-fraud | Min/max summa, tez-tez intent limiti, bir mijozga N faol intent, shubhali pattern log + IP/sessiya monitoringi |
| Audit | `PaymentAuditLog` — har bir o'tish |
| ToS | Userbot faqat **o'z akkauntining o'z xabarlarini** o'qiydi; ommaviy harakatlar yo'q |

---

## 7. Real-time holat (4-talab)
- Bot: holat o'tishida `sendMessage` (edit yoki yangi xabar + inline keyboard).
- Web: Django Channels (mavjud) orqali `/ws/payments/` — admin/status oqimi.
- Status endpoint: `GET /api/v1/payments/{id}/` — polling uchun (fallback).

---

## 8. Hisobotlar (5-talab)
- `GET /api/v1/payments/` — filtr: `status`, `provider`, `from`, `to`, `user`, `plan`.
- `GET /api/v1/payments/export/?format=csv|xlsx` — eksport.
- Dashboard: mavjud `admin/payments` sahifasi + yangi metrikalar (muvaffaqiyat %, o'rtacha tasdiqlash vaqti, unmatched soni).
- Kunlik/haftalik hisobot — management command.

---

## 9. Test rejasi (7-talab)

**Unit**
- Parser: turli Humo xabar formatlari (success/fail/noto'g'ri format).
- Matcher: summa mos/mos emas, vaqt oynasi, allaqachon ishlatilgan intent, bir vaqtda 2 intent.
- State machine: ruxsat etilgan/taqiqlangan o'tishlar.

**Integration**
- Intent yaratish → bildirishnoma in'ektsiyasi → to'lov `completed` + obuna faol.
- Takroriy `tg_message_id` → duplicate, ikkinchi marta hisoblanmaydi.
- Muddati o'tgan intent → `expired`, keyin kelgan to'lov → `unmatched`.
- Imzo noto'g'ri webhook → `403`.
- Summa nomuvofiqligi → `amount_mismatch`.

**Manual/QA**
- Real Humo bot bilan sandbox: kichik summa o'tkazib, uchdan-uchigacha tekshirish.

---

## 10. Kerakli resurslar va ma'lumotlar (sizdan)

| # | Kerak | Izoh / qayerdan |
|---|-------|-----------------|
| 1 | **Namunali Humo bot xabari** (niqoblangan) | **Kritik** — parser shu formatga yoziladi |
| 2 | Humo bot username/id | Xabar yuboruvchi (masalan `@humocardbot`) |
| 3 | `api_id`, `api_hash` | my.telegram.org (savdogar akkaunti) |
| 4 | Telefon raqam + bir martalik kod + 2FA parol | Userbot sessiya ochish uchun (bir marta) |
| 5 | `@BotFather` bot tokeni | Mijoz bilan muloqot boti |
| 6 | Savdogar Humo karta raqami (maskalangan) | To'lov ko'rsatmasi uchun |
| 7 | Uzoq yashovchi hosting (Railway/VPS/Docker) | Userbot uchun (Vercel yaramaydi) |
| 8 | (Tavsiya) Redis | FSM + Celery |

**Muhit o'zgaruvchilari** (`.env`):
```dotenv
TELEGRAM_BOT_TOKEN=
TELEGRAM_API_ID=
TELEGRAM_API_HASH=
TELEGRAM_SESSION_KEY=          # Fernet kaliti (sessiyani shifrlash)
HUMO_MERCHANT_CARD=8600********1234
HUMO_BOT_USERNAME=@humocardbot
PAYMENT_MATCH_WINDOW_MINUTES=15
PAYMENT_UNIQUE_SALT=           # unikal summa generatsiyasi uchun
```

---

## 11. Amalga oshirish rejasi (roadmap)

| Bosqich | Ish | Natija |
|---------|-----|--------|
| **1** | Ushbu spec tasdiqlash + namunali xabar olish | Kelishilgan kontrakt |
| **2** | Model o'zgarishlari + migratsiya + state machine | DB tayyor |
| **3** | Parser + Matcher + anti-fraud + **testlar** | Tasdiqlash yadrosi |
| **4** | Telethon userbot listener (management command) | Bildirishnoma ushlash |
| **5** | aiogram mijoz boti (FSM) | Ko'p bosqichli UX |
| **6** | Real-time xabar + webhook + status endpoint | Kundalik oqim |
| **7** | Hisobotlar + dashboard integratsiyasi | Nazorat |
| **8** | Xavfsizlik hardening + to'liq test suite + QA | Barqaror reliz |

---

## 12. Risklar va cheklovlar

| Risk | Ta'sir | Yumshatish |
|------|--------|-----------|
| Humo bot matni o'zgaradi | Parser buziladi | Regex konfiguratsiya + `unparsed` navbati + ogohlantirish |
| Telegram ToS / akkaunt bloklanishi | Userbot ishlamaydi | Faqat o'z xabarlarini o'qish, ommaviy amal yo'q, zaxira akkaunt |
| Unikal summa to'qnashuvi | Noto'g'ri moslik | Faol intentlar orasida noyob N + vaqt oynasi + audit |
| Sessiya o'g'irlanishi | Akkaunt xavfi | Fernet shifrlash + qat'iy env + loglarda yo'q |
| Ikki marta hisoblash | Moliyaviy xato | `tg_message_id` UNIQUE + idempotent state o'tishi |

---

## 13. Bog'liqliklar (requirements.txt qo'shimchalari)
```txt
telethon>=1.36
aiogram>=3.13
cryptography>=43
celery>=5.4        # (tavsiya) fon vazifalari
redis>=5.0         # (tavsiya)
```

---

## 14. To'lov qismini qo'shish — to'liq talablar manifesti

> Ushbu bo'lim yuqoridagi §2–§13 ni bitta joyga jamlaydi va **mavjud kod** bilan bog'laydi.
> Manba kod: `apps/payments/` (hozirgi `Payment`, `demo_pay`, `subscribe`) — to'liq simulyatsiya.

### 14.1 To'lov provayderi ma'lumotlari

| # | Ma'lumot | Qiymat / manba | Holat |
|---|----------|----------------|-------|
| 1 | Provayder turi | `humo_userbot` (bildirishnoma-tahlil) | Tanlangan |
| 2 | Xabar manbai | `HUMO_BOT_USERNAME` (masalan `@humocardbot`) | Kerak |
| 3 | **Namunali Humo xabar matni** | Sizdan (niqoblangan) | **Kritik** |
| 4 | Savdogar karta raqami (maskalangan) | `HUMO_MERCHANT_CARD` | Kerak |
| 5 | Karta egasi / bank nomi | To'lov ko'rsatmasida | Kerak |
| 6 | Min/max to'lov summasi | `PaymentProviderConfig` | Siyosat |
| 7 | Unikal summa bazasi + oraliq | `50000 + N`, N ∈ 1..999 | Siyosat |
| 8 | Moslashtirish oynasi | `PAYMENT_MATCH_WINDOW_MINUTES` (15) | Kerak |
| 9 | Obuna narxlari (oylik/yillik) | `50000` / `500000` — **super admin** boshqaradi | Mavjud |
| 10 | Parser regex to'plami | `PaymentProviderConfig.patterns` | Xabardan kelib chiqadi |

**Cheklov:** provayderda rasmiy merchant API yo'q (spec §0, §2.1) → to'lov **tasdiqlanishi** bildirishnoma orqali, **qaytarish (refund)** esa faqat qo'lda/admin orqali bo'ladi.

### 14.2 Autentifikatsiya kalitlari va sirlar

| Kalit | Manba | Maqsad | Rotatsiya |
|-------|-------|--------|-----------|
| `TELEGRAM_BOT_TOKEN` | @BotFather | Mijoz boti (Bot API) | Oshkor bo'lsa — revoke |
| `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` | my.telegram.org | Userbot (MTProto) | Kamdan-kam |
| Telefon + kod + 2FA | Savdogar akkaunti | Sessiya ochish (bir marta) | — |
| `TELEGRAM_SESSION_KEY` | O'zimiz (Fernet) | Sessiyani shifrlash | Yillik |
| `PAYMENT_WEBHOOK_SECRET` | O'zimiz | Webhook HMAC imzo | Yillik |
| `PAYMENT_UNIQUE_SALT` | O'zimiz | Unikal summa generatsiyasi | Yillik |
| `HUMO_MERCHANT_CARD` | Savdogar | To'lov ko'rsatmasi | O'zgarsa |
| DB/Redis parollari | Hosting | Infratuzilma | Yillik |

**Saqlash:** faqat `.env` (repoga tushmaydi) yoki prod secret manager. Sessiya **faqat shifrlangan** holda, loglarda ko'rinmaydi.

### 14.3 Texnik hujjatlar va API spetsifikatsiyalari

**Tashqi hujjatlar**
- Telegram Bot API — https://core.telegram.org/bots/api
- MTProto / Telethon — https://docs.telethon.dev
- aiogram 3.x — https://docs.aiogram.dev
- Djangо Channels (mavjud real-time)

**Ichki API (spetsifikatsiya jadvali)** — `apps/payments/` kengaytiriladi:

| Method | Path | Auth | Tavsif |
|--------|------|------|--------|
| POST | `/api/v1/payments/subscribe/` | Foydalanuvchi JWT | Intent yaratadi (real to'lov, `pending`) |
| GET | `/api/v1/payments/` | Foydalanuvchi/Admin | Tarix, filtr, pagination |
| GET | `/api/v1/payments/{id}/` | Egasi/Admin | Bitta to'lov |
| GET | `/api/v1/payments/{id}/status/` | Egasi | Polling uchun holat |
| POST | `/api/v1/payments/{id}/cancel/` | Egasi | Intentni bekor qilish |
| POST | `/api/v1/payments/{id}/refund/` | **Super admin** | Qaytarish (qo'lda) |
| POST | `/api/v1/payments/{id}/manual-match/` | **Super admin** | `unmatched` ni qo'lda ulash |
| POST | `/api/v1/payments/webhook/telegram/` | HMAC imzo | Userbot/bot eventlari |
| GET | `/api/v1/payments/export/` | Admin | CSV/XLSX |

**Webhook spec:** `X-Signature: HMAC-SHA256(body, PAYMENT_WEBHOOK_SECRET)`, `X-Timestamp`, replay oynasi 5 min; 2xx = qabul, 5xx = qayta urinish.

### 14.4 Foydalanuvchi to'lov interfeysi talablari

**Bot FSM (ko'p bosqichli):**
```
/start → Obuna tanlash → Plan (Oylik/Yillik) → Usul (Humo)
      → [Unikal summa + karta + 15 daq taymer] → [Kutilmoqda…]
      → ✅ Tasdiqlandi | ❌ Xato | ⏰ Muddati o'tdi
```

| Talab | Mezon |
|-------|-------|
| Aniqlik | Summa **aynan** ko'rsatiladi; nusxalash tugmasi |
| Ko'rinish | Progress indikator; har bosqichda "orqaga" |
| Real-time | Holat o'zgarganda xabar `edit` qilinadi (yoki yangi + inline) |
| Taymer | 15 daqiqa countdown; tugasa → `expired` |
| Qayta urinish | Xato holatida «Qaytadan» inline tugma |
| Xato matni | §5.3 lug'ati bo'yicha aniq matn |
| Web interfeys | `/profile` yoki `/payments` sahifasida obuna holati + tarix |
| Mobil | Bot interfeysi mobil-first; uzun matn yo'q |

### 14.5 Xavfsizlik standartlari

| Soha | Standart / chora |
|------|------------------|
| Autentifikatsiya | Bot: Telegram identifikatsiyasi; Web: JWT (mavjud) |
| Avtorizatsiya | Har bir user **faqat o'z** to'lovini ko'radi (mavjud `get_queryset`) |
| Sirlar | Env/secret manager; repoga tushmaydi; loglarda yo'q |
| Sessiya | Fernet (AES) shifrlash; `TELEGRAM_SESSION_KEY` alohida |
| Transport | HTTPS/TLS (webhook, API) |
| Webhook | HMAC-SHA256 + timestamp + replay oynasi |
| Idempotentlik | `tg_message_id` UNIQUE + `Payment.idempotency_key` UNIQUE |
| Rate limiting | DRF throttling (intent yaratish, status polling) |
| Anti-fraud | Min/max, noyob summa, bir mijozga N faol intent, shubhali pattern log |
| Audit | `PaymentAuditLog` — har bir holat o'tishi |
| PCI-DSS | Karta ma'lumotlari **saqlanmaydi** (faqat maskalangan) → scope kichik |
| ToS | Userbot faqat o'z akkauntining xabarlarini o'qiydi |

### 14.6 To'lov jarayoni oqimi (batafsil)

```
[Intent] subscribe() ──▶ Payment(created/pending, unikal summa, expires_at=+15daq)
        │
        ├─(mijoz o'tkazma qiladi)─▶ Humo bot xabari
        │
        ├─▶ Userbot ushlaydi (Telethon) ─▶ HumoNotification(tg_message_id UNIQUE)
        │        ├─ duplicate ─▶ to'xtatiladi (log)
        │        ├─ parser xatosi ─▶ parse_status='unparsed' (admin)
        │        └─ parsed ─▶ Matcher
        │                          ├─ mos topilmadi ─▶ 'unmatched' (admin)
        │                          └─ mos topildi ─▶ atomic: processing → completed
        │
        ├─▶ Obuna faollashtiriladi (mavjud subscribe logikasi qayta ishlatiladi)
        ├─▶ Mijozga real-time xabar (§7)
        └─▶ Audit yozuvi (§14.9)

[expired] 15 daqiqada to'lov yo'q ─▶ reconcile_payments job ─▶ expired
[refund] admin ─▶ refunded (qo'lda; Humo API yo'q)
```

### 14.7 Ma'lumotlar bazasi sxemasi (migratsiya checklist)

| # | Model / o'zgarish | Maydonlar | Migratsiya |
|---|--------------------|-----------|------------|
| 1 | `Payment` kengaytma | `provider`, `provider_tx_id` (index), `idempotency_key` (unique), `purpose`, `subscription_plan`, `payload`, `paid_at`, `expires_at`, `matched_at`; `method` ga `humo_userbot` | `payments.0003` |
| 2 | `Payment.STATUS_CHOICES` | `created/processing/expired/refunded` qo'shiladi (spec §4.2) | birga |
| 3 | `HumoNotification` (yangi) | `tg_message_id` (unique), `chat_id`, `raw_text`, `parsed`, `parse_status`, `matched_payment`, `received_at` | `payments.0004` |
| 4 | `PaymentAuditLog` (yangi) | `payment`, `from_status`, `to_status`, `actor`, `note`, `created_at` | birga |
| 5 | `PaymentProviderConfig` (yangi) | `name`, `is_active`, `session_encrypted`, `sender_bot_ids`, `patterns`, `min/max_amount`, `matcher_window_minutes` | birga |
| 6 | (Tavsiya) `SubscriptionPlan` | `code`, `title`, `days`, `price`, `is_active` — **super admin** boshqaradi | `payments.0005` |

**Indekslar:** `Payment(status, -created_at)` (mavjud), `Payment(provider_tx_id)`, `Payment(idempotency_key)` unique, `HumoNotification(tg_message_id)` unique.

### 14.8 Test muhiti sozlamalari

| # | Element | Sozlama |
|---|---------|---------|
| 1 | Alohida **test Telegram akkaunti** | Userbot sinovi uchun (real akkaunt bloklanmasligi uchun) |
| 2 | Alohida **test bot** | @BotFather orqali alohida token |
| 3 | **Mock userbot** | `management/commands/inject_humo_message.py` — xabarni qo'lda kiritadi (tarmoqsiz test) |
| 4 | Sandbox to'lov | Kichik real summa (masalan 100 so'm) uchdan-uchigacha QA uchun |
| 5 | DB | `pytest-django` / Django test DB; CI'da Postgres service |
| 6 | Redis | `fakeredis` yoki CI Redis service |
| 7 | Env | `.env.test`: test tokenlari, `PAYMENT_MATCH_WINDOW_MINUTES=1` |
| 8 | Factory | `Payment`, `HumoNotification` uchun `factory_boy` fixtures |
| 9 | CI | `manage.py test` + parser/matcher unit testlari |

**Mavjud holat:** 98 test o'tadi (`manage.py test`); yangi testlar shu to'plamga qo'shiladi.

### 14.9 Xatolarni qayta ishlash mexanizmlari

| Kod / holat | Sabab | Mexanizm | Foydalanuvchi xabari |
|-------------|-------|----------|---------------------|
| `created/pending` | Intent yaratildi | Kutish + taymer | "To'lovni kuting…" |
| `processing` | Bildirishnoma keldi | Atomic blok | "Tekshirilmoqda…" |
| `completed` | Mos topildi | Obuna faollashdi | "✅ To'lov tasdiqlandi" |
| `amount_mismatch` | Summa boshqacha | Log + unmatched | "AYNAN <summa> o'tkazing" |
| `unparsed` | Format notanish | Admin navbati | — |
| `unmatched` | Intent topilmadi | Admin navbati | "Tekshirilmoqda…" |
| `expired` | 15 daq o'tdi | reconcile job | "Muddati o'tdi, qayta urinib ko'ring" |
| `failed` | Tizim xatosi | Retry + alert | "Xatolik, qo'llab-quvvatlash" |
| `duplicate` | Takroriy xabar | Idempotentlik | ko'rsatilmaydi |
| `invalid_request` | Noto'g'ri summa/plan | 400 | "Noto'g'ri ma'lumot" |
| `forbidden` | Boshqa user to'lovi | 403 | "Ruxsat etilmagan" |
| `rate_limited` | Ko'p urinish | 429 | "Keyinroq urinib ko'ring" |
| `webhook_bad_signature` | Imzo xato | 403 | — |
| `provider_unavailable` | Userbot o'chiq | heartbeat alert | "Vaqtinchalik ishlamayapti" |

**Siyosat:** webhook 5xx → exponential backoff (3 urinish); Telethon `FLOOD_WAIT` → kutish; barcha xatolar `PaymentAuditLog` + Sentry.

### 14.10 Sinov stsenariylari (test cases)

| ID | Stsenariy | Kutilgan natija |
|----|-----------|-----------------|
| T01 | Happy path: intent → to'lov xabari → match | `completed`, obuna faol, audit bor |
| T02 | Takroriy `tg_message_id` | `duplicate`, ikkinchi hisob yo'q |
| T03 | Summa nomuvofiq | `amount_mismatch`, `completed` bo'lmaydi |
| T04 | Muddati o'tgan intent | `expired`; keyingi to'lov → `unmatched` |
| T05 | Format buzilgan xabar | `unparsed`, admin navbati |
| T06 | Bir vaqtda 2 faol intent | To'g'ri intentga mos keladi (noyob summa) |
| T07 | Webhook imzo xato | `403` |
| T08 | Replay (eski timestamp) | rad etiladi |
| T09 | Boshqa user to'lovini ko'rish | `403/404` |
| T10 | Rate limit (ko'p intent) | `429` |
| T11 | Refund (super admin) | `refunded` |
| T12 | `unmatched` ni qo'lda ulash | `completed` |
| T13 | Userbot o'chiq (heartbeat yo'q) | alert; intentlar `pending` |
| T14 | Concurrent complete (poysa) | Faqat bitta `completed` (lock) |

### 14.11 Texnik talablar (infratuzilma va stack)

| # | Talab | Izoh |
|---|-------|------|
| 1 | **Uzoq yashovchi hosting** | VPS / Railway / Docker — userbot serverless'da ishlamaydi (spec §3.2) |
| 2 | **PostgreSQL** | Prod DB (SQLite faqat dev) |
| 3 | **Redis** | Bot FSM + Celery broker |
| 4 | **Celery** | reconcile, hisobot, bildirishnoma |
| 5 | Django 6.1.3 + DRF | Mavjud |
| 6 | Django Channels | Mavjud (real-time web) |
| 7 | `telethon`, `aiogram`, `cryptography` | Yeni bog'liqliklar (§13) |
| 8 | Monitoring | Sentry + userbot heartbeat + uptime |
| 9 | Backup | DB kunlik; sessiya kaliti xavfsiz zaxira |
| 10 | CI/CD | Test + migratsiya + deploy pipeline |

---

# 15. `@PayHumobot` orqali to'lov integratsiyasi — to'liq tahlil (0.2)

> Bu bo'lim foydalanuvchining 1–4-savollariga to'liq javob beradi. §0–§14 dagi
> bildirishnoma-tahlil modeli **zaxira (fallback)** sifatida saqlanadi.

## 15.0 Muhim: faktlarni aniqlashtirish (avval o'qing)

**Tekshiruv natijasi (2026-11-27):**

| Tekshirilgan | Natija |
|---|---|
| `@PayHumobot` uchun **ochiq merchant/developer API hujjati** | **Topilmadi** — ommaviy hujjat, endpoint ro'yxati yoki SDK mavjud emas |
| HUMO tizimining rasmiy Telegram boti | `@HUMOcardbot` — **faqat karta egasi** uchun: balans, bildirishnoma, kartani bloklash. **Savdogar/to'lov API bermaydi** |
| HUMO rasmiy merchant API (Payme/Click tipidagi) | Ommaviy ochiq merchant API yo'q; banklar/orachilar (masalan, to'lov aggregatorlari) orqali beriladi |

**Xulosa:** `@PayHumobot` — HUMO'ning rasmiy boti emas, balki **uchinchi tomon servisi**
(akkaunt/karta ulash + to'lov qabul qilish) bo'lishi ehtimoli yuqori. Uning API kontrakti
**ochiq hujjatlashtirilmagan**, shuning uchun integratsiyaning aniq shakli **bot operatori
(PayHumobot qo'llab-quvvatlash xizmati)** beradigan texnik hujjatdan aniqlanishi **shart**.

> **Muhim:** quyidagi §15.1–§15.2 dagi ro'yxat aynan shu ma'lumotlarni **so'rash uchun
> tayyor so'rovnoma (checklist)**. Bu ro'yxat to'ldirilmasa, integratsiyani kodlashga
> kirishish mumkin emas (noto'g'ri kontrakt = qayta yozish).

## 15.1 Uchta ehtimoliy integratsiya modeli

PayHumobot qaysi modelga mos kelishiga qarab ish hajmi **keskin farq qiladi**:

| Model | Mohiyati | Bizga kerak | Afzallik | Kamchilik / risk |
|---|---|---|---|---|
| **A. Rasmiy merchant API** | PayHumobot REST API beradi: invoice yaratish → to'lov havolasi → webhook/callback | API base URL, `merchant_id`, secret key, webhook imzo sxemasi | Eng ishonchli, real-time, refund mumkin, anti-fraud kuchli | API hujjati yo'q; yuridik shartnoma talab qilishi mumkin |
| **B. Telegram Bot Payments** | PayHumobot Telegram'da **to'lov provayderi** sifatida ro'yxatdan o'tgan; biz `sendInvoice` ishlatamiz | `@BotFather → Payments → provider token`, `provider_token` | Rasmiy Telegram oqimi, 3DS/karta Telegram tomonida, PCI yuki minimal | Provayder ro'yxatida borligini tasdiqlash kerak |
| **C. Bildirishnoma-tahlil (userbot)** | API yo'q; Humo bot xabari Telethon userbot bilan ushlanadi (§0–§14) | `api_id/api_hash`, telefon+sessiya, Fernet kaliti, regex | Hujjatsiz ham ishlaydi | Parser mo'rt, real-vaqt kechikishi, ToS/akkaunt xavfi, refund qo'lda |

**Tanlash tartibi:** avval **A**ni so'rang; bo'lmasa **B**; ikkalasi ham bo'lmasa **C**.
Arxitektura uchta modelni ham qo'llab-quvvatlaydigan qilib quriladi (§15.4).

## 15.2 `@PayHumobot`dan so'raladigan ma'lumotlar — to'liq ro'yxat (1- va 2-savol)

### (a) Merchant / shartnoma darajasi
1. Merchant / savdogar identifikatori (`merchant_id`, `terminal_id`, `mcc`).
2. Komissiya stavkasi (foiz) va undirish tartibi (brutto/netto).
3. To'lov limitlari: min / max summa, kunlik/oylik aylanma limiti.
4. Hisob-kitob (settlement) sikli: T+0 / T+1 / T+N, hisob raqam talabi.
5. Valyuta: faqat UZS yoki ko'p valyuta; kurs siyosati.
6. Refund siyosati va muddati; qisman refund mumkinmi.
7. Yuridik: oferta shartnomasi, talab qilinadigan hujjatlar (yuridik shaxs / YaTT), soliq.
8. Qo'llab-quvvatlash kanali va SLA (javob vaqti, ish vaqti).

### (b) Autentifikatsiya va kalitlar
9. API base URL — **test (sandbox)** va **live (prod)** muhitlari alohida.
10. Auth turi: statik API key ? Bearer JWT ? Basic ? **HMAC imzo** ? yoki ikkalasi.
11. Kalit nomlari va formati: `api_key` / `secret_key` / `client_id` / `client_secret` / `merchant_token`.
12. Kalit rotatsiyasi tartibi (qanday yangilanadi, eski kalit qancha yashaydi).
13. IP allowlist talab qilinadimi (server IP'larini qo'shish).
14. TLS/mTLS talabi; rate limit (so'rov/daqiqa) va `429` siyosati.
15. Sandbox test karta raqamlari va test merchant tokeni.

### (c) To'lov yaratish (invoice/payment intent)
16. Endpoint: method + path (masalan, `POST /invoice/create` — **aniq nomini operator bersin**).
17. Request sxemasi: majburiy maydonlar (`order_id`, `amount`, `currency`, `description`,
    `callback_url`, `return_url`, `expires_at`, `locale`).
18. `amount` formati: **so'm yoki tiyin (×100)** — bu kritik xato manbai.
19. `order_id` (bizning `idempotency_key`) qabul qilinadimi; qayta yuborilsa nima bo'ladi.
20. Response: `payment_id`, `pay_url` / `qr` / `deeplink`, holat, `expire`.
21. Foydalanuvchi tajribasi: redirect (hosted page) ? QR ? inline tugma ? bot ichida FSM ?

### (d) Holat, webhook va idempotentlik
22. Webhook URL qabul qilinadimi; yoki biz **polling** qilishimiz kerakmi (status endpoint).
23. Imzo sarlavhasi va algoritmi (masalan `X-Signature: HMAC-SHA256(body, secret)`), timestamp/replay.
24. Webhook retry siyosati (necha marta, qanday interval, qaysi HTTP kodda qayta yuboriladi).
25. Holatlar lug'ati: `created|pending|paid|failed|cancelled|expired|refunded` — **aynan shu atamalar**.
26. Bir to'lov uchun bir necha webhook kelishi mumkinmi (idempotentlik kafolati).

### (e) Hisobot va solishtirish (reconciliation)
27. Tranzaksiya tarixi / statement API (kunlik, oylik).
28. Hisobot formati (JSON/CSV) va yuklab olish endpointi.
29. Nizolarni hal qilish tartibi (chargeback, unmatched to'lov).

### (f) Xavfsizlik va muvofiqlik
30. Karta ma'lumotlari bizga tegadimi (PCI-DSS scope)? Tokenizatsiya bormi?
31. 3-D Secure majburiymi; hostda amalga oshiriladimi?
32. Loglarda qanday maydonlarni saqlash taqiqlanadi (PAN/CVV).
33. Shaxsiy ma'lumotlar (ism, telefon) uzatiladimi; maxfiylik siyosati.

### (g) Operatsion
34. Monitoring/alerting: to'lov holati haqida operator tomonidan ogohlantirish bormi.
35. Texnik qo'llab-quvvatlash kontaktlari (Telegram, telefon, email) — javob vaqti.
36. Kutilmagan uzilish (downtime) tarixi; status sahifasi.

> **Natija:** yuqoridagi 36 band to'ldirilgach, `PaymentProviderConfig` (§14.7 #5) modeli
> to'ldiriladi va parser/webhook kodi **aniq kontrakt** asosida yoziladi.

## 15.3 API kalitlardan tashqari yana nima kerak (2-savol, qo'shimcha)

Faqat API kalit yetarli emas. Integratsiya uchun **qo'shimcha resurslar**:

| # | Resurs | Nega kerak | Holat (joriy loyiha) |
|---|---|---|---|
| 1 | **Ochiq HTTPS domen + barqaror URL** | Webhook/callback qabul qilish | ⚠️ Railway URL bor, barqarorlikni tasdiqlash kerak |
| 2 | **Doimiy (uzoq yashovchi) backend hosting** | Webhook + job'lar + (C) modelda userbot | ⚠️ Railway Docker bor; userbot uchun mos |
| 3 | **PostgreSQL** | Prod DB, tranzaksiya butunligi | ⚠️ `.env`da `DATABASE_URL` ixtiyoriy — prod'da majburiy qilish kerak |
| 4 | **Redis** | FSM, kesh, Celery, idempotent lock | ❌ Yo'q (hozir LocMem/InMemory) |
| 5 | **Celery (yoki cron)** | reconcile, hisobot, timeout job | ❌ Yo'q |
| 6 | **Mijoz boti tokeni** (`@BotFather`) | Foydalanuvchi bilan muloqot, FSM | ❌ Yo'q |
| 7 | **To'lov provayder tokeni** (Model B) | `sendInvoice` uchun | ❌ Aniqlanishi kerak |
| 8 | **Userbot sessiyasi** (Model C) | `api_id/api_hash` + telefon + Fernet kaliti | ❌ Yo'q |
| 9 | **Webhook secret + idempotency kaliti** | Imzo tekshirish, replay himoyasi | ⚠️ Env'da yo'q |
| 10 | **Secret manager / xavfsiz env** | Kalitlar repoga tushmasligi | ✅ `.env.production.example` bor, qiymatlar to'ldirilmagan |
| 11 | **Monitoring (Sentry) + heartbeat** | Xatolarni real-vaqt aniqlash | ❌ Yo'q |
| 12 | **Backup strategiyasi** | DB kunlik + kalitlar zaxirasi | ❌ Yo'q |
| 13 | **Yuridik shaxs / hisob raqam** | Settlement (pul tushishi) uchun | ❓ Biznes tomonidan |
| 14 | **Retention siyosati** | To'lov tarixini saqlash muddati (buxgalteriya) | ❌ Belgilanmagan |
| 15 | **DRF throttling scope** | To'lov endpointlarini suiiste'moldan himoya | ⚠️ Umumiy bor, maxsus scope yo'q |

## 15.4 Arxitektura (uchta modelni ham qamrab oladi)

```
                    ┌──────────────────────────────────────────┐
   Web (Next.js)    │  /subscription  →  POST /payments/subscribe/
   Telegram bot     │  apps/telegram_bot (aiogram, FSM)
                    └───────────────┬──────────────────────────┘
                                    ▼
                    ┌──────────────────────────────────────────┐
                    │  apps/payments                            │
                    │   services.PaymentIntentService           │
                    │   providers/base.PaymentProvider (abstract)│
                    │     ├── providers/payhumobot_api.py   (A)  │
                    │     ├── providers/telegram_payments.py(B)  │
                    │     └── providers/humo_userbot.py     (C)  │
                    │   Matcher + State machine + Anti-fraud     │
                    └───────────────┬──────────────────────────┘
                                    ▼
              ┌──────────────────────────────────────────────┐
              │  Webhook:  POST /api/v1/payments/webhook/... │
              │  Job:      reconcile_payments (Celery beat)  │
              │  DB:       PostgreSQL  ·  Cache/Lock: Redis   │
              └──────────────────────────────────────────────┘
```

**Yangi/yangilanadigan modullar:**
- `apps/payments/providers/` — `base.py` (interfeys) + model uchun implementatsiya.
- `apps/payments/services.py` — intent yaratish, tasdiqlash, obuna faollashtirish.
- `apps/telegram_bot/` — aiogram bot (FSM) *(Model A/B uchun ham kerak)*.
- `apps/payments/management/commands/` — `reconcile_payments.py`, `inject_test_payment.py`.
- Model o'zgarishlari — §14.7 bilan bir xil (`Payment` kengaytma, `HumoNotification`,
  `PaymentAuditLog`, `PaymentProviderConfig`, `SubscriptionPlan`).

**Mavjud holat (kod bazasi):**
- `Payment` modeli — [models.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/models.py) — faqat 3 holat (`pending/completed/failed`), kengaytirilmagan.
- `subscribe` va `demo_pay` — [views.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/views.py) — **to'lov simulyatsiya qilinadi** (real to'lov yo'q).
- Frontend obuna sahifasi — [page.tsx](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/frontend/src/app/subscription/page.tsx) — 5 ta usul tugmasi (payme/click/uzum/visa/master), lekin backend'da real oqim yo'q.
- `apps/payments/tests.py`, `admin.py` — **bo'sh** (testlar va admin registratsiyasi yo'q).
- `apps/telegram_bot` — **mavjud emas**.

## 15.5 Bajarilishi kerak bo'lgan ishlar hajmi (3-savol)

Hajm **modelga bog'liq** (complexity: S=kichik, M=o'rta, L=katta):

| # | Ish | Model A | Model B | Model C |
|---|-----|:---:|:---:|:---:|
| 1 | Model o'zgarishlari + migratsiyalar (§14.7) | M | M | M |
| 2 | `PaymentProvider` interfeysi + implementatsiya | M | S | L |
| 3 | Intent/to'lov yaratish API + unikal summa | M | S | M |
| 4 | Webhook qabul + imzo + idempotentlik | M | S | — |
| 5 | Parser + Matcher (regex, vaqt oynasi) | — | — | L |
| 6 | State machine + audit log + anti-fraud | M | M | M |
| 7 | Telegram bot (aiogram FSM, ko'p bosqichli) | L | L | L |
| 8 | Userbot listener (Telethon, uzoq jarayon) | — | — | L |
| 9 | reconcile/timeout job (Celery) | M | M | M |
| 10 | Obuna faollashtirish integratsiyasi (qayta ishlatish) | S | S | S |
| 11 | Refund (API yoki qo'lda/admin) | M | S | S |
| 12 | Hisobot + eksport (CSV/XLSX) | M | M | M |
| 13 | Admin panel: unmatched/unparsed navbat, qo'lda match | M | M | L |
| 14 | Frontend: obuna + holat + tarix sahifasi | M | M | M |
| 15 | Real-time (Channels `/ws/payments/`) | S | S | M |
| 16 | Testlar (unit + integration + QA) | L | M | L |
| 17 | Xavfsizlik hardening + monitoring + backup | M | M | L |
| 18 | Infratuzilma (Redis, Celery, PG, secret) | M | M | L |

**Umumiy hajm:** Model **A ≈ eng kam** (webhook kontrakti aniq bo'lsa), Model **C ≈ eng ko'p**
(parser mo'rtligi + userbot operatsiyasi). Hozirgi kodda **hech biri bajarilmagan** —
barchasi noldan quriladi (faqat `Payment` modeli va obuna sahifasi qisman mavjud).

## 15.6 Texnik cheklovlar va risklar (3-savol)

| # | Cheklov / risk | Ta'sir | Yumshatish |
|---|---|---|---|
| 1 | **PayHumobot API hujjati yo'q** | Contrakt noaniq → qayta yozish | §15.2 so'rovnomasini to'ldirish — **1-qadam** |
| 2 | HUMO'da ochiq merchant API yo'qligi | Model A/B mavjud bo'lmasligi mumkin | Aggregator (iSettle/CLICK/PAYME) alternativasi |
| 3 | Vercel serverless userbot'ni ushlab turolmaydi | Model C ishlamaydi | Railway/VPS/Docker (§3.2) |
| 4 | SQLite redeploy'da o'chadi (Railway) | Tranzaksiya yo'qoladi | Prod'da PostgreSQL majburiy |
| 5 | Settlement/refund API yo'q bo'lishi | Pulni qaytarish qo'lda | Refund siyosatini oldindan kelishish |
| 6 | Unikal summa to'qnashuvi (Model C) | Noto'g'ri moslash | Noyob `N` + vaqt oynasi + audit |
| 7 | Webhook takrorlanishi | Ikki marta hisoblash | `idempotency_key` UNIQUE + lock |
| 8 | Panika: `amount` so'm/tiyin aralashuvi | 100× xato | Formatni kontraktda qat'iy belgilash + test |
| 9 | Telegram ToS / akkaunt bloklash (Model C) | To'lov to'xtaydi | Faqat o'z xabarlarini o'qish, zaxira akkaunt |
| 10 | PCI-DSS: karta ma'lumotlari | Muvofiqlik scope | Kartani saqlamaslik (tokenizatsiya/hosted) |
| 11 | Test muhiti yo'qligi | Prod'da sinov xavfli | Sandbox merchant + mock inject |
| 12 | Loyihada `apps/payments` testi/admin yo'q | Regress xavfi | §15.9 test rejasi |

## 15.7 Kutilayotgan natijalar (Definition of Done) (3-savol)

**Funksional:**
1. Foydalanuvchi web yoki bot orqali obunani tanlaydi → **real to'lov** oqimi boshlanadi.
2. To'lov muvaffaqiyatli bo'lsa — obuna **avtomatik** faollashadi (`is_subscribed=True`, `subscription_end`).
3. To'lov holati **real-vaqt** (bot xabari + web) ko'rinadi.
4. Har bir to'lov **to'liq tarix** bilan saqlanadi va eksport qilinadi.
5. Xato holatlar (muddati o'tgan, summa mos emas, dublikat) **aniq matn** bilan qaytariladi.

**Texnik (mezonlar):**
- Webhook/imzo tekshiruvi `403` bilan to'g'ri rad etadi (imzo xato bo'lsa).
- Bir xil to'lov **hech qachon ikki marta** hisoblanmaydi (idempotentlik testi o'tadi).
- `unmatched`/`unparsed` holatlar admin navbatida ko'rinadi va **qo'lda ulash** mumkin.
- To'liq test to'plami yashil (`manage.py test` + yangi testlar).
- Barcha sirlar `.env`/secret manager'da; repoda maxfiy qiymat yo'q.

## 15.8 Amalga oshirish qadamlari ketma-ketligi (4-savol)

| Qadam | Ish | Chiqish (artifact) | Bog'liq |
|---|---|---|---|
| **1** | PayHumobot operatoriga §15.2 so'rovnomasini yuborish | Texnik hujjat / API kontrakti | — |
| **2** | Modelni tasdiqlash (A/B/C) + yuridik shartnoma | Tasdiqlangan spetsifikatsiya | 1 |
| **3** | Infratuzilma: PostgreSQL, Redis, Celery, secret manager, HTTPS domen | Ishlaydigan prod skeleti | 2 |
| **4** | Model o'zgarishlari + migratsiyalar (§14.7) + state machine | DB + migratsiya | 2 |
| **5** | `PaymentProvider` interfeysi + tanlangan model implementatsiyasi | `providers/*.py` | 3,4 |
| **6** | Intent yaratish API + unikal summa + anti-fraud + throttling | `POST /payments/subscribe/` (real) | 5 |
| **7** | Webhook qabul + imzo + idempotentlik (yoki parser+matcher) | Webhook endpoint | 5 |
| **8** | Obuna faollashtirish + audit log integratsiyasi | Automatik faollashuv | 6,7 |
| **9** | Telegram bot (aiogram FSM) — ko'p bosqichli UX | `apps/telegram_bot` | 6 |
| **10** | Real-time holat (Channels `/ws/payments/`) + status endpoint | WS + polling | 8 |
| **11** | reconcile/timeout job + refund oqimi | Celery task + admin action | 8 |
| **12** | Admin panel: unmatched/unparsed navbat, qo'lda match, hisobot | Admin sahifalar | 7,8 |
| **13** | Frontend: obuna + holat + tarix sahifasi | `/subscription`, `/profile` | 6,10 |
| **14** | **Sinovlar** (unit + integration + sandbox QA) — §15.9 | Yashil testlar + QA hisoboti | barchasi |
| **15** | Xavfsizlik hardening + monitoring + backup + yuklama sinovi | Prod reliz | 14 |

## 15.9 Sinov talablari va sifat standartlari (4-savol)

### 15.9.1 Test muhiti
| # | Element | Sozlama |
|---|---|---|
| 1 | **Sandbox / test merchant** | PayHumobot test kaliti (Model A/B) yoki mock (Model C) |
| 2 | **Alohida test bot** | `@BotFather` — alohida token (prod botga tegmaslik) |
| 3 | **Mock inject** | `management/commands/inject_test_payment.py` — tarmoqsiz test |
| 4 | **Test DB** | `pytest-django` / Django test DB; CI'da PostgreSQL service |
| 5 | **Fake Redis** | `fakeredis` yoki CI Redis service |
| 6 | **`.env.test`** | Test tokenlari; `MATCH_WINDOW=1` daqiqa |
| 7 | **Factory** | `factory_boy` — `Payment`, `HumoNotification`, `PaymentProviderConfig` |

### 15.9.2 Test holatlari (majburiy)
| ID | Stsenariy | Kutilgan natija |
|----|-----------|-----------------|
| T01 | Happy path: intent → to'lov → webhook/match | `completed`, obuna faol, audit yozuvi |
| T02 | Takroriy webhook/`tg_message_id` | Idempotent — ikkinchi hisob **yo'q** |
| T03 | Summa nomuvofiq | `amount_mismatch`, `completed` emas |
| T04 | Muddati o'tgan intent (TTL) | `expired`; keyingi to'lov → `unmatched` |
| T05 | Buzilgan/notanish payload | `unparsed`, admin navbati |
| T06 | Bir vaqtda 2 faol intent | To'g'ri intentga mos (noyob summa) |
| T07 | Webhook imzo xato | `403` |
| T08 | Replay (eski timestamp) | rad etiladi |
| T09 | Boshqa user to'lovini ko'rish | `403/404` |
| T10 | Rate limit (ko'p intent) | `429` |
| T11 | Refund (super admin) | `refunded` |
| T12 | `unmatched` qo'lda ulash | `completed` |
| T13 | Provayder/userbot o'chiq (heartbeat yo'q) | alert; intentlar `pending` |
| T14 | Concurrent complete (poysa) | Faqat **bitta** `completed` (lock) |
| T15 | `amount` so'm/tiyin chegarasi | To'g'ri konversiya (100× xato yo'q) |

### 15.9.3 Sifat standartlari (Quality Gates)
| Soha | Standart |
|---|---|
| **Kod** | DRF konventsiyalari; `select_related/prefetch_related` (N+1 yo'q); lint 0 xato; `manage.py check` toza |
| **Testlar** | Yangi kod uchun unit qamrov ≥ 80%; barcha T01–T15 o'tadi; CI yashil |
| **Xavfsizlik** | Sirlar repoda yo'q; HMAC imzo; idempotentlik; throttling; HTTPS; PCI scope minimal |
| **Audit** | Har bir holat o'tishi `PaymentAuditLog`ga yoziladi |
| **Idempotentlik** | Webhook va `Payment` o'tishlari takrorlanishga chidamli |
| **Kuzatuv** | Sentry + provayder heartbeat + webhook failure alert |
| **Ishonchlilik** | Webhook 5xx → exponential backoff (3 urinish); `FLOOD_WAIT` → kutish |
| **Hujjat** | Har bir endpoint spetsifikatsiyada (§14.3) qayd etilgan |
| **Ma'lumot** | Retention siyosati belgilangan; backup kunlik |
| **UX** | Har bosqichda aniq holat; taymer; «Qaytadan» tugmasi; mobil-first |

> **Definition of Done (yakuniy):** T01–T15 yashil **+** sandbox'da kichik real to'lov
> uchdan-uchigacha o'tgan **+** xavfsizlik hardening bajarilgan **+** admin unmatched
> navbati ishlaydi.

# 16. Yakuniy qaror va amalga oshirilgan ish (0.3)

## 16.0 Qabul qilingan qaror

`@PayHumobot` ochiq merchant API bermasligi (§15.0) va yuridik shaxs/YaTT hali
ochilmagani sababli **Model A/B/C rad etildi**. Tanlangan yo'l —

> **Payme (Paycom) Merchant API** — rasmiy, hujjatlashtirilgan, O'zbekistonda
> standart hisob-kitob kanali. To'lovni **web ilova o'zi tasdiqlaydi**
> (server-side confirm), obuna esa faqat Payme `PerformTransaction` chaqiruvidan
> keyin faollashadi.

Hozircha **faqat Payme** qo'llanadi; Click/Uzum/Visa sahifada ko'rsatiladi, lekin
`Tez kunda` holatida o'chirilgan.

## 16.1 Amalga oshirilgan (kod)

| Qism | Fayl | Holat |
|---|---|---|
| Model kengaytmalari (`order_id`, `plan`, Payme maydonlari, obuna mantiqi) | [models.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/models.py) | ✅ |
| Payme JSON-RPC servisi (6 metod) + checkout havolasi + Basic-auth | [payme.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/payme.py) | ✅ |
| `subscribe` (pending + `pay_link`), `status/<order_id>`, `PaymeMerchantView` | [views.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/views.py) | ✅ |
| Webhook marshruti `POST /api/v1/payments/payme/` | [urls.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/urls.py) | ✅ |
| `PAYME_ID`, `PAYME_KEY`, `PAYME_RETURN_URL`, throttling | [settings.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/config/settings.py) | ✅ |
| Migratsiya (0003) | `apps/payments/migrations/0003_*.py` | ✅ |
| Testlar (22 ta — auth, 6 metod, subscribe, status) | [tests.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/tests.py) | ✅ 22/22 yashil (keyin 37/37, §17) |
| Frontend: `pay_link`ga yo'naltirish + holat polling + Payme/karta tanlovi | [page.tsx](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/frontend/src/app/subscription/page.tsx) | ✅ |

## 16.2 To'lov oqimi (amaldagi)

```
Frontend: POST /payments/subscribe/ {plan, method:'payme'}
   → backend: Payment(pending, order_id) yaratadi, pay_link qaytaradi
   → brauzer Payme checkout'ga o'tadi (checkout.paycom.uz/<base64>)
Payme → POST /payments/payme/ : CheckPerformTransaction → CreateTransaction
                             → PerformTransaction
   → backend: status=completed, activate_subscription() (is_subscribed, +N kun)
Payme → brauzer PAYME_RETURN_URL (/subscription)ga qaytadi
   → frontend 3 sekundda bir marta GET /payments/status/<order_id>/
   → completed bo'lsa: /profile'ga o'tadi va obuna ko'rsatiladi
```

## 16.3 Ishlab chiqarishga chiqishdan oldin (operator ishlari)

1. `kabinet.paycom.uz`da merchant ochish → `PAYME_ID` va `PAYME_KEY` olish.
2. Payme kabinetida callback: `https://<domen>/api/v1/payments/payme/`.
3. `PAYME_RETURN_URL=https://<domen>/subscription` ni `.env`ga kiritish.
4. Sandbox'da kichik real to'lov (`T01`) uchdan-uchigacha tekshirish.
5. `Payment` modelini admin panelga ro'yxatdan o'tkazish (tarix/kuzatuv uchun).

# 17. Kartaga o'tkazma + SMS-forward (0.4)

## 17.0 Nega bu kerak

Payme merchant yaqin muddatda ochilmasligi mumkin, shu bilan birga **kartani
almashtirish** ehtiyoji bor. Muammo: shaxsiy/hususiy kartaga **P2P to'lov API'si
yo'q**, ya'ni "pul tushdimi?" degan savolga bank orqali avtomatik javob olishning
yagona yo'li — **bank SMS'ini o'qish**. Shu sabab quyidagi yarim avtomatik yechim
tanlandi:

1. Super admin o'z kartasini **panel orqali** kiritadi/o'zgartiradi.
2. Foydalanuvchi kartaga **aynan noyob summani** o'tkazadi.
3. Bank SMS'i **SMS-forwarder ilova** orqali serverga yuboriladi.
4. Server SMS matnidagi summani noyob summa bilan solishtirib, to'lovni
   **avtomatik tasdiqlaydi** va obunani faollashtiradi.

## 17.1 Noyob summa (payable_amount)

Har bir karta to'loviga narxga **takrorlanmas tiyin** qo'shiladi
(masalan `50 000.00` → `50 000.37`). Shunday qilib bir vaqtda kelgan bir nechta
bank SMS'i bir-biriga aralashmaydi — har bir SMS aniq bitta to'lovga bog'lanadi.
Mos kelmagan SMS'lar `SmsInbox` jurnaliga yoziladi (admin ko'rigi uchun).

## 17.2 Amalga oshirilgan (kod)

| Qism | Fayl | Holat |
|---|---|---|
| `PaymentSettings`, `SmsInbox`, `Payment.payable_amount/confirmed_*`, `approve()/reject()` | [models.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/models.py) | ✅ |
| SMS tahlili (noyob summani qidirish, jurnal) | [sms.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/sms.py) | ✅ |
| `card-info` (ochiq), `subscribe`da `card` tarmog'i, `SmsWebhookView` | [views.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/views.py) | ✅ |
| Webhook marshruti `POST /api/v1/payments/sms-webhook/` | [urls.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/urls.py) | ✅ |
| Admin: `payments/settings/` (GET/PUT, super admin), `payments/<id>/action/` (tasdiq/rad) | [views.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/dashboard/views.py) · [urls.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/dashboard/urls.py) | ✅ |
| Django admin: `Payment`, `PaymentSettings`, `SmsInbox` | [admin.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/admin.py) | ✅ |
| Migratsiya (0004) | `apps/payments/migrations/0004_*.py` | ✅ |
| Testlar (37/37, `CardPayment`+`SmsWebhook`+`AdminPaymentManagement`) | [tests.py](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/apps/payments/tests.py) | ✅ |
| Super admin UI: karta sozlamalari + tasdiq/rad tugmalari | [page.tsx](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/frontend/src/app/admin/payments/page.tsx) | ✅ |
| Foydalanuvchi UI: karta raqami + noyob summa + holat polling | [page.tsx](file:///d:/loyihalar/House__shop-main%20%E2%80%94%20%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F/frontend/src/app/subscription/page.tsx) | ✅ |

## 17.3 Oqim

```
Super admin: /admin/payments → "To'lov sozlamalari" → karta raqami/egasi/bank
           → "Kartaga o'tkazma" yoqiladi → Saqlash
Foydalanuvchi: /subscription → "Kartaga o'tkazma" usulini tanlaydi
   → POST /payments/subscribe/ {plan, method:'card'}
   → backend: Payment(pending, payable_amount=noyob) yaratadi
   → frontend: karta raqami + AYNAN noyob summani ko'rsatadi
Foydalanuvchi: shu summani kartaga o'tkazadi
Bank → SMS-forwarder → POST /payments/sms-webhook/ (X-SMS-Token)
   → sms.register_sms(): matndan noyob summani topadi → payment.approve()
   → status=completed, activate_subscription()
Foydalanuvchi sahifasi: GET /payments/status/<order_id>/ → completed → /profile
```

`SmsWebhook` ikki xil token bilan himoyalanadi (`X-SMS-Token` sarlavhasi yoki
`?token=`), `hmac.compare_digest` orqali solishtiriladi. `sms_auto_confirm`
o'chirilgan bo'lsa, SMS faqat jurnalga yoziladi va admin qo'lda tasdiqlaydi.

## 17.4 Ishga tushirish (operator)

1. `/admin/payments` → "To'lov sozlamalari" bo'limida kartani kiritish va
   "Kartaga o'tkazma"ni yoqish.
2. Telefonga **SMS-forwarder** ilova (masalan "SMS to URL"/"SMS Forwarder")
   o'rnatish; webhook URL va tokenni panelda ko'rsatilgan qiymatlar bilan
   sozlash (bank SMS'i yuboriladigan manba filtrlanadi).
3. Test SMS yuborib, `SmsInbox` jurnalida ko'rinishini va to'lov avtomatik
   tasdiqlanishini tekshirish.
4. Karta o'zgarsa — panelda yangi raqamni kiritish (eski pending to'lovlar
   o'z noyob summasi bilan amal qiladi).
