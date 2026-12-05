# Xavfsizlik tahlili hisoboti — House Shop

**Sana:** 2026-12-04
**Qamrov:** Django (DRF) backend + Next.js frontend
**Usul:** statik kod tahlili (qo'lda + kod bo'ylab izlash). Har bir da'vo kodda satr-satr tekshirildi; tasdiqlanmagan da'volar "xavf topilmadi" bo'limiga o'tkazildi.

---

## 1. Umumiy xulosa

Kod bazasi **avvaldan jiddiy xavfsizlik ishlovi o'tkazilgan** (izohlarda `V-1`…`V-12` belgilari bor): IP-bloklash, brute-force hisoblagichi, JWT blacklist/rotate, fayl yuklash allowlist'i, IDOR'ga qarshi ownership tekshiruvlari, E2E shifrlash uchun ochiq kalit. Shu sababli topilgan **haqiqiy** zaifliklar kam va asosan frontend XSS va himoya chuqurligi (defense-in-depth) muammolaridir.

Xavf darajalari bo'yicha:

| Daraja | Soni | Asosiy mavzu |
|--------|------|--------------|
| High | 1 | AI chat XSS |
| Medium | 3 | Default `AllowAny`, mass-assignment, parol o'zgartirishda throttle yo'q |
| Low | 6 | Cache multi-worker, JWT muddatlari, avtorizatsiya izchilligi, upload validatsiyasi, SSRF, SMS webhook (olib tashlanadi) |

---

## 2. Topilmalar (tasdiqlangan)

### 2.1 [HIGH] AI yordamchi chatida XSS

**Fayllar:**
- `frontend/src/components/AIAssistant.tsx` — `renderMarkdown` (58–64-satr), `dangerouslySetInnerHTML` (213-satr)
- `frontend/src/app/admin/ai-assistant/page.tsx` — shu naqsh (55–61, 188-satr)

**Muammo:** `renderMarkdown()` matnni regex orqali HTML'ga aylantiradi va natija `dangerouslySetInnerHTML` bilan render qilinadi. Bu funksiya:
1. HTML'ni escape qilmaydi → xabar ichidagi `<img src=x onerror=...>` kabi har qanday HTML bajariladi.
2. `[matn](url)` havolalarida sxemani tekshirmaydi → `[x](javascript:alert(1))` ishlaydi.

Har ikkala rol (foydalanuvchi va assistant) xabarlari shu yo'ldan o'tadi. Foydalanuvchi kiritishi va AI javobi (yoki fallback javoblari) orqali bajarilishi mumkin → reflected/stored XSS. Admin panelidagi nusxa admin akkauntini nishonga olishi mumkin.

**Tavsiya:** `renderMarkdown`ni xavfsiz qilish: avval HTML'ni escape qilish, havolalarda faqat `http:`/`https:` sxemalariga ruxsat, `rel="noopener noreferrer"` qo'shish; yoki `dompurify` kabi kutubxona bilan sanitize qilib, keyin render qilish.

---

### 2.2 [MEDIUM] DRF global default permission = `AllowAny`

**Fayl:** `config/settings.py` (261–263-satr)

**Muammo:** `DEFAULT_PERMISSION_CLASSES = AllowAny`. Har bir view aniq `permission_classes` yozmasa, endpoint ochiq bo'ladi. Bu himoya chuqurligi uchun xatoli — kelajakda qo'shilgan yangi endpoint e'tibordan chetda qolib, avtomatik himoyasiz bo'lib qoladi.

**Tavsiya:** Default'ni `IsAuthenticated` qilib, ochiq (public) endpoint'larga aniq `AllowAny` belgilash. Buning uchun barcha ochiq endpoint'lar ro'yxatini tuzib chiqish kerak (properties/materials/services list+retrieve, users list/retrieve/top, ratings read, news/site-settings read, AI public chat, healthcheck va h.k.).

---

### 2.3 [MEDIUM] Mass-assignment — `ServiceProviderCreateSerializer`

**Fayl:** `apps/services/serializers.py` (14–17-satr)

**Muammo:** `class Meta: exclude = ['user']` ishlatilgan. Natijada modelning boshqa maydonlari (`completed_projects`, `is_available`, `certification`, `hourly_rate` va h.k.) foydalanuvchi tomonidan to'g'ridan-to'g'ri yoziladi. Foydalanuvchi o'z profilida "bajarilgan loyihalar" sonini yoki boshqa ko'rsatkichlarni soxtalashtirishi mumkin.

**Tavsiya:** `exclude` o'rniga aniq `fields` ro'yxati; hisoblanadigan/ishonchsiz maydonlarni (`completed_projects` kabi) `read_only_fields`ga qo'shish.

---

### 2.4 [MEDIUM] Parolni o'zgartirishda throttle yo'q

**Fayl:** `apps/accounts/views.py` (109–126-satr, `ProfileView.post`)

**Muammo:** `settings.py`da `password_change: '10/hour'` throttle rate mavjud (283-satr), lekin bu view'ga `throttle_scope` belgilanmagan. Joriy parolni cheksiz urinib ko'rish mumkin (online brute-force).

**Tavsiya:** `ProfileView`ga `throttle_scope = 'password_change'` (yoki metod darajasida) qo'shish.

---

### 2.5 [LOW] SMS webhook zaifliklari — *olib tashlanadi*

**Fayllar:** `apps/payments/views.py` (`SmsWebhookView`, 505–552), `apps/payments/sms.py` (35–50)

**Muammolar:**
- `throttle_classes = []` — throttle yo'q (token brute-force, DoS).
- Token `X-SMS-Token` sarlavhasidan **yoki** `?token=` query parametridan qabul qilinadi (521-satr) → token server loglariga tushishi mumkin.
- `find_matching_payment` summani matn ichidan substring sifatida qidiradi; replay himoyasi yo'q.

**Eslatma:** "chuqur olib tashlash" qaroriga ko'ra bu endpoint va butun to'lov moduli o'chiriladi — shu bilan bu zaiflik yuzasi ham yo'qoladi. Alohida tuzatish talab qilinmaydi.

---

### 2.6 [LOW] Boshqa topilmalar

| ID | Daraja | Fayl | Muammo | Tavsiya |
|----|--------|------|--------|---------|
| S-CACHE-1 | Low | `config/settings.py` (316–324) | Brute-force hisoblagichi `LocMemCache`da → ko'p worker'li prodda samarasiz | Prodda `REDIS_URL`ni majburiy qilish |
| S-JWT-1 | Low | `config/settings.py` (289–291) | Access 2 soat, refresh 14 kun — uzoq | Access 15–30 daq, refresh 7 kun |
| S-AUTHZ-1 | Low | `apps/accounts/views.py` (172–243), `apps/ai/views.py` (54–67), `apps/dashboard/views.py` | Admin tekshiruvi view metodi ichida (permission class emas) — mo'rt naqsh | Markaziy `IsAdmin`/`IsSuperAdmin` permission class + `User.is_admin_user` property |
| S-INPUT-1 | Low | `apps/materials/serializers.py`, `apps/accounts/serializers.py` | Material/avatar rasmlari uchun hajm/tur validatsiyasi yo'q | Property'dagi validatorlarni qayta ishlatish (masalan, ≤2MB) |
| S-SSRF-1 | Low | `apps/dashboard/views.py` (~958–975) | Admin AI `api_base_url`ni ixtiyoriy URL'ga o'zgartira oladi (SSRF) | Ruxsat etilgan domenlar allowlist'i (faqat super admin) |

---

## 3. Tekshirilgan, lekin XAVF TOPILMAGAN (shaffoflik uchun)

Quyidagi taxminlar kodda tekshirilib, **zaiflik emasligi** aniqlandi:

- **Payme autentifikatsiyasi bo'sh kalitda o'chib qolmaydi** — `apps/payments/payme.py` (96–110): `PAYME_KEY` bo'sh bo'lsa funksiya `False` qaytaradi (rad etadi); taqqoslash `hmac.compare_digest` bilan. *Xavf yo'q.* (Bu modul baribir olib tashlanadi.)
- **Shikoyat `retrieve`да IDOR yo'q** — `apps/complaints/views.py` (16–20): `get_queryset` oddiy foydalanuvchi uchun faqat o'z shikoyatlarini qaytaradi. *Xavf yo'q.*
- **Imtiyoz oshirish (privilege escalation) yo'q** — `apps/accounts/serializers.py` (117–134): `AdminUserSerializer`da `is_admin`, `is_super_admin`, `is_active` — `read_only`. *Xavf yo'q.*
- **`.env` maxfiy ma'lumot oshkor qilmaydi** — `.gitignore`da (8-satr); fayl ichida faqat bo'sh AI kaliti va konfiguratsiya. *Xavf yo'q.*
- **SQL injection / kod bajarilishi yo'q** — `.raw()`, `.extra()`, `cursor.execute`, `os.system`, `subprocess`, `eval()`, `pickle` topilmadi.
- **Property mass-assignment yo'q** — `PropertyDetailSerializer` (`fields='__all__'`) faqat `retrieve` (o'qish) uchun; yozishda alohida `Create`/`Update` serializerlar ishlatiladi.

---

## 4. Rejalashtirilgan tuzatishlar (xavfsizlikni oshirish)

Tasdiqingizdan so'ng quyidagilar bajariladi (to'lov/limit/obuna olib tashlanishi bilan birgalikda birlashtirilib):

1. **XSS tuzatish** — AI chat `renderMarkdown`+`dangerouslySetInnerHTML` (2 fayl) → xavfsiz render (escape + URL allowlist) yoki `dompurify`.
2. **Default permission** — `AllowAny` → `IsAuthenticated`; barcha ochiq endpoint'larga aniq `AllowAny`. Ochiq endpoint'lar ro'yxatini tuzib chiqish.
3. **Mass-assignment** — `ServiceProviderCreateSerializer`: aniq `fields` + `read_only` hisoblanadigan maydonlar.
4. **Throttle** — `ProfileView` (parol o'zgartirish) uchun `password_change` scope.
5. **Avtorizatsiya izchilligi** — `apps/accounts/permissions.py` (yoki shunga o'xshash) markaziy `IsAdmin`/`IsSuperAdmin` klasslari + `User.is_admin_user` property; inline tekshiruvlarni almashtirish.
6. **Upload validatsiyasi** — material/avatar rasmlari uchun hajm/tur cheklovi.
7. **Pruodda kesh** — `DEBUG=False` bo'lsa `REDIS_URL`ni talab qilish (brute-force hisoblagichi ishonchli bo'lishi uchun).
8. **JWT muddatlari** — access/refresh'ni qisqartirish.
9. **SSRF** — AI `api_base_url` uchun domen allowlist'i.

*Izoh:* 2.5-band (SMS webhook) va Payme bilan bog'liq sirt **chuqur olib tashlash** natijasida yo'qoladi.

---

## 5. Keyingi qadam

Ushbu hisobotni tasdiqlaganingizdan so'ng quyidagi ish rejasi bo'yicha kod o'zgarishlari boshlanadi:
1. To'lov + limit + obuna (chuqur) olib tashlash (model/DB/API/frontend).
2. Yuqoridagi 9 ta xavfsizlik tuzatishi.
3. 4 ta yangi funksiya: saqlangan qidiruv + favorites, bildirishnomalar markazi, shikoyat/review sifatini oshirish, admin analitika paneli.
4. Backend testlar + migratsiyalar + frontend type-check/build; barqarorlikni ta'minlash.
