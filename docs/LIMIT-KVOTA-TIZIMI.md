# Limit / Kvota tizimi

Foydalanuvchi guruhiga (kasbiga) qarab bepul e'lon va mahsulot yuklash limitini
belgilash, limitni real vaqtda nazorat qilish, limit tugaganda to'lov talab qilish
va to'lovdan keyin qo'shimcha kvota berish tizimi.

## 1. Arxitektura

| Komponent | Fayl | Vazifasi |
|---|---|---|
| `LimitPolicy` | [models.py](../apps/payments/models.py) | Guruh bo'yicha limit va narxlar (`max_listings`, `max_materials`, `extra_listing_price`, `extra_material_price`) |
| `QuotaLog` | [models.py](../apps/payments/models.py) | Har bir limit hodisasi jurnali (ruxsat, kvota ishlatilishi, blok, kvota qo'shish/olib qo'yish) |
| `Payment` | [models.py](../apps/payments/models.py) | `kind` (`listing`/`material`), `credits`; `grant_credits`/`revoke_credits` orqali kvota beradi/qaytarib oladi |
| Kvota yadrosi | [quota.py](../apps/payments/quota.py) | `enforce_quota`, `get_quota_status`, `get_slot_status`, `get_quota_history`, `get_quota_stats` |
| API | [views.py](../apps/payments/views.py) | `quota`, `quota/history`, `quota/stats`, `buy-extra` |
| Admin | [views.py](../apps/dashboard/views.py) | `AdminLimitPolicyView` (CRUD), `AdminQuotaLogView` (jurnal) |

Bonus kvotalar `User.bonus_listings` va `User.bonus_materials` maydonlarida saqlanadi.

## 2. Limitni nazorat qilish (`enforce_quota`)

`enforce_quota(user, kind, amount=1)` yangi yozuvdan **oldin** chaqiriladi:

1. **Limit ichida** — ruxsat beriladi va `QuotaLog(action='allowed')` yoziladi.
2. **Bepul joy yetmaydi, bonus yetarli** — bonusdan yechiladi (atomik),
   `QuotaLog(action='credit_used')` yoziladi.
3. **Hech narsa yetmaydi** — `QuotaLog(action='blocked')` yoziladi va
   `PaymentRequired` (HTTP **402**) ko'tariladi.

> Diqqat: funksiya ataylab atomik blok bilan o'ralmagan — `blocked` jurnal yozuvi
> `PaymentRequired` ko'tarilganda ham saqlanib qolishi kerak. Faqat bonus yechish
> qismi `transaction.atomic()` ichida bajariladi.

Admin (`is_admin`/`is_super_admin`) uchun cheklov qo'llanmaydi (`unlimited`).

## 3. Kirish parametrlari

- **`kind`** — sinonimlar qabul qilinadi va normallashtiriladi:

  | Sinonim | Standart qiymat |
  |---|---|
  | `listing`, `listings`, `property`, `properties`, `elon`, `e'lon` | `listing` |
  | `material`, `materials`, `product`, `products`, `mahsulot` | `material` |

- **`amount`** — bir vaqtda band qilinadigan joylar soni (1..1000).

Noto'g'ri `kind` yoki `amount` uchun `InvalidQuotaKind` ko'tariladi.

## 4. API endpointlar

### Foydalanuvchi uchun (`/api/v1/payments/`)

| Metod | Yo'l | Tavsif |
|---|---|---|
| GET | `quota/` | To'liq limit holati. `?kind=property` — faqat bitta tur uchun (`slot`). |
| GET | `quota/history/` | Hodisalar jurnali. Filtrlar: `kind`, `action`, `limit` (1..100), `offset`. |
| GET | `quota/stats/` | Jamlanma statistika: `total`, `allowed`, `credit_used`, `blocked`, `credits_added`. |
| POST | `buy-extra/` | Qo'shimcha kvota sotib olish. `kind` (sinonim), `quantity` (1..100), `method`. |

### Super admin uchun (`/api/v1/dashboard/`)

| Metod | Yo'l | Tavsif |
|---|---|---|
| GET/POST | `limits/` | Limit siyosatlari ro'yxati / yangi guruh qo'shish |
| PUT/DELETE | `limits/<id>/` | Tahrirlash / o'chirish (`default` o'chirilmaydi) |
| GET | `quota-logs/` | Barcha foydalanuvchilar bo'yicha limit jurnali (`kind`, `action`, `user`, `q`, `limit`, `offset`) |

## 5. Javob formati

Limit tugaganda (HTTP 402) javob tanasi:

```json
{
  "error": "Bepul limit tugadi. Davom etish uchun qo'shimcha joy to'lov qilib xarid qiling.",
  "code": "payment_required",
  "kind": "listing",
  "used": 2,
  "limit": 2,
  "amount": 1,
  "missing": 1,
  "price": "20000.00",
  "price_total": "20000.00",
  "quota": { "...": "to'liq limit holati" }
}
```

Noto'g'ri filtr/parametr uchun HTTP **400** va `code` bilan aniq xatolik xabari
qaytariladi (`invalid_quota_kind`, `invalid_quota_filter`, `invalid_quota_request`).

## 6. Jurnal va statistika

`QuotaLog` amallari:

- `allowed` — limit ichida ruxsat berildi
- `credit_used` — qo'shimcha kvota ishlatildi
- `blocked` — limit tugadi, to'lov talab qilindi
- `credits_added` — to'lovdan keyin kvota qo'shildi
- `credits_revoked` — to'lov bekor qilindi, kvota olib qo'yildi

Tarix va statistika so'rovlarini tezlashtirish uchun indekslar mavjud:
`(user, -created_at)`, `(user, kind, -created_at)`, `(user, action, -created_at)`.
Statistika bitta aggregate so'rovda hisoblanadi.

## 7. Xavfsizlik va optimizatsiya

- Limit tekshiruvi **yozuv yaratishdan oldin** (real vaqtda) bajariladi.
- `buy-extra` uchun `payment_create` throttle (soatiga 20) qo'llanadi.
- Admin uchun faqat `IsSuperAdminOnly` ruxsati; `default` siyosat o'chirilmaydi.
- Har bir muhim amal `log_action` (AuditLog) va `QuotaLog`ga yoziladi.
- Og'ir hisob-kitoblar bitta DB so'roviga yig'ilgan (N+1 oldi olinadi).

## 8. Testlar

`apps/payments/tests.py` — `QuotaExtensionTests`:

- Sinonimlar va `amount` validatsiyasi
- `enforce_quota` bonus sarfi / 402 blok
- `quota/history` filtrlari, sahifalash, 400 xatoliklar
- `quota/stats` aggregate
- `buy-extra` sinonim va miqdor validatsiyasi
- Kvota berilishi/qaytarilishi jurnalga yozilishi
- Admin `quota-logs` va ruxsatlar

Ishga tushirish:

```powershell
& ".\.venv\Scripts\python.exe" manage.py test apps.payments
```
