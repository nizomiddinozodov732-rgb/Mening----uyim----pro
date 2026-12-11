# AI bilim bazasi (RAG-lite)

AI yordamchining javoblarini boyitish, aniqlashtirish va ko'p tilli qo'llab-quvvatlashni
kuchaytirish uchun vektor (embedding) qidiruvga asoslangan bilim bazasi tizimi.

## 1. Maqsad va yondashuv

Yordamchi javob berganda faqat statik system prompt'ga tayanmaydi — so'rovga **eng mos
bilim bo'laklarini** topib, ularni prompt'ga qo'shadi (RAG-lite: retrieval-augmented
generation). Bu quyidagilarni ta'minlaydi:

- **Aniqroq javoblar** — domen bilimlari (narxlar, qurilish, huquq, soliq, ipoteka)
  javobda hisobga olinadi.
- **Murakkab savollarni tahlil** — bir nechta bo'lak (top-k) kontekst sifatida beriladi.
- **Ko'p tillilik** — uz/ru/en bo'laklari va promptlar so'rov tiliga mos tanlanadi.

Qamrov: ko'chmas mulk, qurilish, materiallar, ipoteka/kredit, soliq/huquq va
platformadan foydalanish bo'yicha bilimlar (uz/ru/en).

## 2. Arxitektura

| Komponent | Fayl | Vazifasi |
|---|---|---|
| `KnowledgeEntry` | [models.py](../apps/ai/models.py) | Bilim bo'lagi: sarlavha, matn, kategoriya, til, teglar, manba + vektor (`embedding`, `embedding_model`, `content_hash`) |
| Embedding | [embeddings.py](../apps/ai/embeddings.py) | Matnni vektorga o'girish: API rejimi (`/embeddings`) yoki mahalliy (offline) hashing |
| Retriever | [retriever.py](../apps/ai/retriever.py) | Kosinus o'xshashligi bo'yicha top-k qidiruv; indeks keshda |
| Seed | [knowledge/entries.py](../apps/ai/knowledge/entries.py) | 27 ta dastlabki bo'lak (har biri uz/ru/en) |
| Loader | [knowledge/loader.py](../apps/ai/knowledge/loader.py) | `sync_entries` (idempotent upsert + embedding) |
| Buyruq | [management/commands/build_knowledge_base.py](../apps/ai/management/commands/build_knowledge_base.py) | `python manage.py build_knowledge_base [--force]` |
| Migratsiya | [migrations/0002_seed_knowledge_base.py](../apps/ai/migrations/0002_seed_knowledge_base.py) | Yangi o'rnatishda bazani avtomatik to'ldiradi |
| Integratsiya | [services.py](../apps/ai/services.py), [views.py](../apps/ai/views.py), [serializers.py](../apps/ai/serializers.py) | Promptga qo'shish, til tanlash, endpoint |
| Admin | [admin.py](../apps/ai/admin.py) | Bo'laklarni qo'lda qo'shish/tahrirlash + embeddingni qayta hisoblash |

## 3. Embedding moduli

Ikki rejim qo'llab-quvvatlanadi (ikkalasi ham L2-normalizatsiya qilinadi — o'xshashlik
skalyar ko'paytma = kosinus bilan hisoblanadi):

1. **API rejimi** — `AI_EMBEDDING_MODEL` berilganda OpenAI-mos `/embeddings` endpoint
   chaqiriladi (yuqori sifatli semantik vektorlar).
2. **Mahalliy (offline) rejim** — kalit/limit bo'lmasa yoki API xatolik bersa, feature
   hashing usulida deterministik vektor hisoblanadi (`LOCAL_MODEL_NAME = 'local-hashing-v2'`).

Mahalliy algoritm (v2) belgilarga ajratishda quyidagilarni birlashtiradi:

- **so'z (unigram) + qo'shni so'z juftligi (bigram)** — ibora mosligi;
- **belgi 4-gramlar** — o'zbek/rus qo'shimchalari va so'z shakllariga chidamlilik
  (masalan, "narxi" ↔ "narxlari");
- **musbat og'irliklar** (xesh belgisisiz) + sublinear TF (`1 + log(tf)`) — xesh
  to'qnashuvlarini yumshatib, mos matnlar orasidagi o'xshashlikni barqaror oshiradi.

> Algoritm o'zgarganda `LOCAL_MODEL_NAME` versiyasi ko'tariladi — keyingi
> `build_knowledge_base` barcha yozuvlarni avtomatik qayta embed qiladi.

## 4. Qidiruv (retriever)

`retriever.search(query, lang=None, top_k=None, min_score=0.12)`:

1. **Indeks** — aktiv yozuvlar vektorlari Django keshida saqlanadi
   (`AI_KB_INDEX_TTL`); baza o'zgarganda `invalidate_index()` versiyani oshiradi.
2. **Model tanlash** — `resolve_model()`: sozlangan model bazada bo'lmasa, bazadagi
   mavjud modelga qaytadi (embedding konfiguratsiyasi o'zgarsa ham qidiruv ishlayveradi).
3. **Til filtri** — `lang` berilganda faqat shu til (yoki `any`) yozuvlari ko'riladi.
4. **Reyting** — kosinus skori `min_score` dan yuqori bo'lganlar kamayish tartibida
   `top_k` gacha qaytariladi.

## 5. Integratsiya (chat oqimi)

[services.py](../apps/ai/services.py):

- `get_user_system_prompt(lang)` — uz/ru/en uchun mos prompt (`USER_SYSTEM_PROMPTS`).
- `_augment_with_knowledge(system_prompt, messages, lang)` — oxirgi foydalanuvchi
  xabari bo'yicha qidirib, mos bo'laklarni promptga qo'shadi. KB o'chirilgan/bo'sh
  yoki xatolik bo'lsa — prompt o'zgarmaydi.
- `chat(..., lang=None, augment=False)` va `chat_stream(..., lang=None, augment=False)`
  — til va bilimni qo'llaydi.

[views.py](../apps/ai/views.py):

- `AIChatView` (`/api/v1/ai/chat/`): `supports_lang = True`, `use_knowledge = True`.
- `AdminAIChatView`: standart — admin prompt o'zgarmaydi (til/KB o'chirilgan).
- So'rovdagi `lang` (yoki `?lang=`) uz/ru/en bo'lmasa — `None` (o'zbekcha standart).

Frontend: [ai.ts](../frontend/src/lib/ai.ts) `askAI`/`askAIStream` `lang`ni yuboradi;
[AIAssistant.tsx](../frontend/src/components/AIAssistant.tsx) joriy tilni uzatadi.

## 6. Sozlamalar (`config/settings.py`)

| Sozlama | Standart | Vazifasi |
|---|---|---|
| `AI_KB_ENABLED` | `True` | Bilim bazasi (RAG-lite) yoqilgan/o'chirilgan |
| `AI_KB_TOP_K` | `4` | Javobga qo'shiladigan bo'laklar soni |
| `AI_KB_INDEX_TTL` | `300` | Indeks keshining yashash muddati (sekund) |
| `AI_EMBEDDING_MODEL` | `''` | Berilganda API rejimi; bo'sh bo'lsa — mahalliy |
| `AI_EMBEDDING_BASE` | `''` | Embedding API bazaviy URL (bo'sh bo'lsa — `AI_API_BASE`) |
| `AI_EMBEDDING_DIM` | `512` | Mahalliy vektor o'lchami |

## 7. Ma'lumotlarni yangilash (avtomatlashtirish)

```bash
# Faqat o'zgarganlar / model almashganlar uchun embeddingni qayta hisoblaydi
python manage.py build_knowledge_base

# Barcha yozuvlarni majburan qayta embed qiladi
python manage.py build_knowledge_base --force
```

- Buyruq **idempotent**: qayta ishga tushirilsa dublikat yaratmaydi, o'zgarmagan
  yozuvlarni qayta embed qilmaydi.
- Seed'da yo'q bo'lib qolgan yozuvlar (external_id bo'yicha) **nofaol** qilinadi.
- Yozuvni admin orqali qo'lda tahrirlash ham qo'llab-quvvatlanadi; admin sahifasidagi
  "embeddingni qayta hisoblash" amali `reembed_entries`ni chaqiradi.
- Yangi o'rnatishda baza **migratsiya orqali avtomatik** to'ldiriladi (mahalliy
  embedding, tarmoqsiz).

## 8. Sinov va natijalar

Testlar: [apps/ai/tests.py](../apps/ai/tests.py) — jami 51 test (`python manage.py test apps.ai`).

| Test sinfi | Nima tekshiriladi |
|---|---|
| `EmbeddingsTests` | deterministiklik, L2 normalizatsiya, bo'sh matn, o'xshash matnlar yaqinligi, API→mahalliy zaxira |
| `RetrieverTests` | mos bo'lakni topish, til filtri, `min_score`, bo'sh so'rov, KB o'chirilgan, model tanlash |
| `KnowledgeLoaderTests` | birinchi sinxron (created), idempotentlik (skipped), model almashsa qayta embed, `--force`, nofaol qilish |
| `BuildKnowledgeBaseCommandTests` | buyruq bazani to'ldiradi va idempotent |
| `KnowledgeAugmentTests` | promptga bo'lak qo'shish; KB o'chirilgan/bo'sh bo'lsa o'zgarmaslik |
| `AIChatKnowledgeViewTests` | endpoint `lang` va `augment`ni servisga uzatadi; noma'lum til → `None` |
| `SystemPromptLangTests` | tilga mos system prompt tanlanishi |

Mahalliy (offline) qidiruv sifati — namuna so'rovlar (birinchi natija):

| So'rov | Topilgan bo'lak |
|---|---|
| `kvartira narxi Toshkent` | Toshkentda kvartira narxlari |
| `kadastr raqami tekshirish` | Kadastr raqami va uni tekshirish |
| `материалы цены` | Основные стройматериалы и цены |

## 9. Ishlash samaradorligi va resurslar

- Vektorlar kompakt (512-o'lchamli, L2-normalizatsiya) — xotira tejamkor.
- Indeks keshda (Django cache) — har so'rovda DB o'qishsiz; TTL bilan boshqariladi.
- Kichik domen bazasi uchun kosinus skori Python'da hisoblanadi (tez va arzon).
- Javob keshidagi kabi bir xil so'rovlar qayta hisoblanmaydi; throttling
  (`ai_chat` scope) yuklamani cheklaydi.
