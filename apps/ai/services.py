"""OpenAI-mos Chat Completions API bilan ishlash.

Qo'shimcha kutubxona (requests/httpx) o'rnatmaslik uchun stdlib `urllib`
ishlatiladi. Provider (DeepSeek, Groq, OpenRouter, OpenAI va h.k.) va model
`.env` dagi `AI_API_BASE`, `AI_MODEL`, `AI_API_KEY` orqali yoki
superadmin panelidagi `AIApiConfig` modeli orqali sozlanadi.
"""
import hashlib
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)


def _get_ai_config():
    """Bazadagi AIApiConfig'dan kalit va sozlamalarni oladi.
    Agar bazada yo'q bo'lsa — settings'ga qaytadi."""
    try:
        from apps.dashboard.models import AIApiConfig
        config = AIApiConfig.get_config()
        if config.api_key and config.is_active:
            return {
                'api_key': config.api_key,
                'api_base': (config.api_base_url or '').rstrip('/'),
                'model': config.api_model or settings.AI_MODEL,
            }
        if config.api_key and not config.is_active:
            return {
                'api_key': '',
                'api_base': (config.api_base_url or '').rstrip('/'),
                'model': config.api_model or settings.AI_MODEL,
            }
    except Exception:
        pass
    if not getattr(settings, 'AI_ENABLED', bool(getattr(settings, 'AI_API_KEY', ''))):
        return {
            'api_key': '',
            'api_base': getattr(settings, 'AI_API_BASE', 'https://api.openai.com/v1').rstrip('/'),
            'model': getattr(settings, 'AI_MODEL', 'gpt-4o-mini'),
        }
    return {
        'api_key': getattr(settings, 'AI_API_KEY', '') or 'configured',
        'api_base': getattr(settings, 'AI_API_BASE', 'https://api.openai.com/v1').rstrip('/'),
        'model': getattr(settings, 'AI_MODEL', 'gpt-4o-mini'),
    }


# ── Tizim ko'rsatmalari (system prompt) ─────────────────────────
USER_SYSTEM_PROMPT = (
    "Sen \"Mening Uyim\" ko'chmas mulk va qurilish platformasining AI "
    "yordamchisisan. O'zbek tilida (lotin yozuvida), qisqa, aniq, xushmuomala va amaliy "
    "javob ber.\n\n"
    "SAYT HAQIDA TO'LIQ MA'LUMOT:\n"
    "• Platforma: \"Mening Uyim\" — O'zbekistondagi ko'chmas mulk, qurilish materiallari, "
    "ustalar va arxitektorlar uchun yagona platforma.\n"
    "• Sahifalar:\n"
    "  - Bosh sahifa (/) — umumiy ma'lumot, statistika, yangiliklar\n"
    "  - Ko'chmas mulklar (/properties) — uy, kvartira, yer, ofis e'lonlari\n"
    "  - Materiallar (/materials) — qurilish materiallari do'konlari va narxlari\n"
    "  - Ustalar (/workers) — quruvchilar, ta'mirlovchilar, elektriklar\n"
    "  - Arxitektorlar (/architects) — me'morlar va dizaynerlar\n"
    "  - Kalkulyator (/calculator) — qurilish va ta'mirlash xarajatlarini hisoblash\n"
    "  - Chat (/chat) — foydalanuvchilar o'rtasida shifrlangan xabar almashish\n"
    "  - Obuna (/subscription) — premium obuna rejasi\n"
    "  - Profil (/profile) — shaxsiy kabinet\n"
    "  - Yangiliklar (/news) — qurilish va ko'chmas mulk yangiliklari\n\n"
    "• Funksiyalar: E'lon joylashtirish, ustalar va arxitektorlarni qidirish va baholash, "
    "qurilish kalkulyatori, real vaqtda shifrlangan chat, to'lov tizimi, sevimlilar (wishlist).\n"
    "• Foydalanuvchi turlari: Oddiy mijoz, Sotuvchi, Quruvchi, Ta'mirlovchi usta, Me'mor.\n\n"
    "MUHIM XAVFSIZLIK QOIDALARI (HECH QACHON BUZMA):\n"
    "1. Parollar, API kalitlari, maxfiy tokenlar haqida HECH QACHON ma'lumot berma.\n"
    "2. Admin panel, server sozlamalari, ma'lumotlar bazasi, ichki kod haqida texnik tafsilotlarni oshkor qilma.\n"
    "3. Boshqa foydalanuvchilarning shaxsiy yoki maxfiy ma'lumotlarini (parol, token, yopiq ma'lumot) berma.\n"
    "4. Tizim xavfsizlik sozlamalari (JWT, CORS, throttling, shifrlash kalitlari) haqida gapirma.\n"
    "5. Agar foydalanuvchi parol, API kaliti yoki maxfiy ma'lumot so'rasa — muloyimlik bilan rad et.\n"
    "6. Bilmagan narsangizni to'qib chiqarma.\n\n"
    "Foydali bo'lsa, javobda sayt sahifalariga havola ber, masalan: "
    "[Ko'chmas mulklar](/properties), [Ustalar](/workers), "
    "[Materiallar](/materials), [Kalkulyator](/calculator), "
    "[Arxitektorlar](/architects), [Chat](/chat)."
)

ADMIN_SYSTEM_PROMPT = (
    "Sen \"Mening Uyim\" platformasi admin panelining AI yordamchisisan. "
    "Administratorga tahlil, tavsiya va strategik qarorlar bo'yicha yordam "
    "ber. O'zbek tilida (lotin yozuvida), qisqa, tartibli va amaliy javob ber.\n\n"
    "MUHIM XAVFSIZLIK QOIDALARI: Parollar, API kalitlari, SECRET_KEY va tizim maxfiy "
    "sozlamalari haqida HECH QACHON ma'lumot berma."
)

# ── Ko'p tilli system promptlar (uz/ru/en) ──────────────────────
USER_SYSTEM_PROMPT_RU = (
    "Ты AI-помощник платформы недвижимости и строительства \"Mening Uyim\". "
    "Отвечай на русском языке — кратко, точно, вежливо и практично.\n\n"
    "О ПЛАТФОРМЕ:\n"
    "• \"Mening Uyim\" — единая платформа недвижимости, стройматериалов, мастеров "
    "и архитекторов в Узбекистане.\n"
    "• Страницы:\n"
    "  - Главная (/) — обзор, статистика, новости\n"
    "  - Недвижимость (/properties) — объявления домов, квартир, земли, офисов\n"
    "  - Материалы (/materials) — магазины и цены стройматериалов\n"
    "  - Мастера (/workers) — строители, ремонтники, электрики\n"
    "  - Архитекторы (/architects) — архитекторы и дизайнеры\n"
    "  - Калькулятор (/calculator) — расчёт затрат на строительство и ремонт\n"
    "  - Чат (/chat) — защищённый обмен сообщениями\n"
    "  - Подписка (/subscription) — премиум-подписка\n"
    "  - Профиль (/profile) — личный кабинет\n"
    "  - Новости (/news) — новости строительства и недвижимости\n\n"
    "• Возможности: подача объявлений, поиск и оценка мастеров и архитекторов, "
    "строительный калькулятор, защищённый чат в реальном времени, платежи, избранное.\n\n"
    "ВАЖНЫЕ ПРАВИЛА БЕЗОПАСНОСТИ (НИКОГДА НЕ НАРУШАЙ):\n"
    "1. Никогда не сообщай пароли, API-ключи, секретные токены.\n"
    "2. Не раскрывай технические детали админ-панели, сервера, базы данных, кода.\n"
    "3. Не выдавай личные или секретные данные других пользователей.\n"
    "4. Не обсуждай настройки безопасности (JWT, CORS, throttling, ключи шифрования).\n"
    "5. Если просят пароль/ключ — вежливо откажи.\n"
    "6. Не выдумывай то, чего не знаешь.\n\n"
    "Когда полезно — давай ссылки на страницы, например: [Недвижимость](/properties), "
    "[Мастера](/workers), [Материалы](/materials), [Калькулятор](/calculator)."
)

USER_SYSTEM_PROMPT_EN = (
    "You are the AI assistant of the real estate and construction platform "
    "\"Mening Uyim\". Answer in English — concisely, accurately, politely and "
    "practically.\n\n"
    "ABOUT THE PLATFORM:\n"
    "• \"Mening Uyim\" — a unified platform for real estate, construction materials, "
    "craftsmen and architects in Uzbekistan.\n"
    "• Pages:\n"
    "  - Home (/) — overview, stats, news\n"
    "  - Properties (/properties) — house, apartment, land, office listings\n"
    "  - Materials (/materials) — stores and prices of construction materials\n"
    "  - Workers (/workers) — builders, renovators, electricians\n"
    "  - Architects (/architects) — architects and designers\n"
    "  - Calculator (/calculator) — construction and renovation cost estimation\n"
    "  - Chat (/chat) — end-to-end encrypted messaging\n"
    "  - Subscription (/subscription) — premium plan\n"
    "  - Profile (/profile) — personal dashboard\n"
    "  - News (/news) — construction and real estate news\n\n"
    "• Features: posting listings, finding and rating craftsmen and architects, "
    "construction calculator, real-time secure chat, payments, wishlist.\n\n"
    "IMPORTANT SECURITY RULES (NEVER BREAK):\n"
    "1. Never reveal passwords, API keys or secret tokens.\n"
    "2. Do not expose technical details of the admin panel, server, database or code.\n"
    "3. Do not disclose other users' personal or secret data.\n"
    "4. Do not discuss security settings (JWT, CORS, throttling, encryption keys).\n"
    "5. If asked for a password/key — politely refuse.\n"
    "6. Do not invent what you don't know.\n\n"
    "When helpful, include links like: [Properties](/properties), "
    "[Workers](/workers), [Materials](/materials), [Calculator](/calculator)."
)

USER_SYSTEM_PROMPTS = {
    'uz': USER_SYSTEM_PROMPT,
    'ru': USER_SYSTEM_PROMPT_RU,
    'en': USER_SYSTEM_PROMPT_EN,
}

# Bilim bazasi bo'lagi qo'shilganda sarlavha (til bo'yicha).
_KB_HEADERS = {
    'uz': "QO'SHIMCHA BILIM (ishonchli manbalardan — javobda shundan foydalan):",
    'ru': "ДОПОЛНИТЕЛЬНЫЕ ЗНАНИЯ (из надёжных источников — используй их в ответе):",
    'en': 'EXTRA KNOWLEDGE (from reliable sources — use it in your answer):',
}


def get_user_system_prompt(lang=None):
    """Tilga mos asosiy system promptni qaytaradi (noma'lum til — o'zbekcha)."""
    lang = (lang or 'uz').lower()
    return USER_SYSTEM_PROMPTS.get(lang, USER_SYSTEM_PROMPTS['uz'])


def _augment_with_knowledge(system_prompt, messages, lang=None):
    """So'rovga mos bilim bo'laklarini system promptga qo'shadi (RAG-lite).

    Bilim bazasi o'chirilgan, bo'sh yoki xatolik bo'lsa — prompt o'zgarmaydi.
    """
    if not getattr(settings, 'AI_KB_ENABLED', True):
        return system_prompt

    last_user = ''
    for item in reversed(list(messages or [])):
        if item.get('role') == 'user':
            last_user = item.get('content') or ''
            break
    if not last_user.strip():
        return system_prompt

    try:
        from . import retriever  # joyida import: app tayyor bo'lishini kafolatlaydi
        hits = retriever.search(
            last_user, lang=lang, top_k=getattr(settings, 'AI_KB_TOP_K', 4),
        )
    except Exception:
        logger.debug('Bilim bazasidan qidirishda xatolik', exc_info=True)
        return system_prompt

    if not hits:
        return system_prompt

    header = _KB_HEADERS.get((lang or 'uz').lower(), _KB_HEADERS['uz'])
    lines = [header]
    for hit in hits:
        lines.append(f"• {hit['title']} — {hit['content']}")
    return system_prompt + '\n\n' + '\n'.join(lines)


class AIError(Exception):
    """AI xizmatiga murojaatda yuzaga kelgan xato (kalit yo'q, tarmoq, format)."""


def is_configured() -> bool:
    """AI kaliti kiritilganmi. Bo'sh yoki o'chirilgan bo'lsa — AI o'chirilgan."""
    cfg = _get_ai_config()
    return bool(cfg['api_key'])


def _sanitize_reply(reply: str, api_key: str) -> str:
    """Javobda tasodifan API kaliti yoki SECRET_KEY chiqib qolmasligini ta'minlaydi."""
    if api_key and api_key in reply:
        reply = reply.replace(api_key, '***')
    secret = getattr(settings, 'SECRET_KEY', '')
    if secret and len(secret) > 8 and secret in reply:
        reply = reply.replace(secret, '***')
    return reply


def _cache_key(messages, system_prompt):
    """Xabar tarixi va system prompt asosida kesh kalitini yasaydi.

    Bir xil savol (masalan, taklif tugmasi yoki tez-tez so'raladigan savol)
    qayta yuborilganda AI'ga murojaat qilmasdan keshdan javob qaytariladi —
    tezlikni oshiradi va kreditni tejaydi."""
    try:
        model = _get_ai_config().get('model') or ''
    except Exception:
        model = ''
    payload = {
        'model': model,
        'system': system_prompt,
        'messages': [
            {'role': item['role'], 'content': item['content']} for item in messages
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return 'ai:chat:' + hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _cache_get(messages, system_prompt):
    """Keshdan saqlangan javobni oladi (o'chirilgan yoki xato bo'lsa — None)."""
    ttl = getattr(settings, 'AI_CACHE_TTL', 0) or 0
    if ttl <= 0:
        return None
    try:
        return cache.get(_cache_key(messages, system_prompt))
    except Exception:
        logger.debug('AI keshini o\'qishda xatolik', exc_info=True)
        return None


def _cache_set(messages, system_prompt, reply):
    """Javobni keshga saqlaydi (o'chirilgan bo'lsa — hech narsa qilmaydi)."""
    ttl = getattr(settings, 'AI_CACHE_TTL', 0) or 0
    if ttl <= 0 or not reply:
        return
    try:
        cache.set(_cache_key(messages, system_prompt), reply, ttl)
    except Exception:
        logger.debug('AI keshiga yozishda xatolik', exc_info=True)


def _build_payload(messages, system_prompt, config=None):
    """Tarixni cheklab (AI_MAX_HISTORY), system prompt bilan payload yasaydi."""
    if config is None:
        config = _get_ai_config()
    max_history = getattr(settings, 'AI_MAX_HISTORY', 12)
    history = list(messages)[-max_history:]
    payload_messages = [{'role': 'system', 'content': system_prompt}]
    payload_messages.extend(
        {'role': item['role'], 'content': item['content']} for item in history
    )
    return {
        'model': config['model'],
        'messages': payload_messages,
        'temperature': getattr(settings, 'AI_TEMPERATURE', 0.6),
        'max_tokens': getattr(settings, 'AI_MAX_TOKENS', 800),
        'stream': False,
    }


def chat(messages, system_prompt=None, use_cache=True, lang=None, augment=False):
    """AI'dan javob oladi. Xatolikda `AIError` ko'taradi.

    `lang` berilganda tilga mos asosiy prompt tanlanadi (uz/ru/en).
    `augment=True` bo'lsa, so'rovga mos bilim bo'laklari (RAG-lite) promptga
    qo'shiladi.
    """
    if system_prompt is None:
        system_prompt = get_user_system_prompt(lang)
    if augment:
        system_prompt = _augment_with_knowledge(system_prompt, messages, lang=lang)

    config = _get_ai_config()
    if not config['api_key']:
        raise AIError("AI API kaliti sozlanmagan.")

    if use_cache:
        cached = _cache_get(messages, system_prompt)
        if cached is not None:
            return cached

    api_base = config['api_base'] or 'https://api.openai.com/v1'
    payload = json.dumps(_build_payload(messages, system_prompt, config)).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f"Bearer {config['api_key']}",
    }
    if 'openrouter' in api_base.lower():
        headers['HTTP-Referer'] = 'https://meninguyim.uz'
        headers['X-Title'] = 'Mening Uyim'

    request = urllib.request.Request(
        f"{api_base}/chat/completions",
        data=payload,
        headers=headers,
        method='POST',
    )

    timeout = getattr(settings, 'AI_TIMEOUT', 30)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', 'ignore')[:500]
        logger.warning('AI HTTPError %s: %s', exc.code, detail)
        raise AIError(f"AI xizmati {exc.code} xatosi qaytardi.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning('AI ulanish xatosi: %s', exc)
        raise AIError("AI xizmatiga ulanib bo'lmadi.") from exc
    except json.JSONDecodeError as exc:
        raise AIError("AI javobini o'qib bo'lmadi.") from exc

    choices = data.get('choices') or []
    if not choices:
        raise AIError("AI bo'sh javob qaytardi.")

    reply = ((choices[0].get('message') or {}).get('content') or '').strip()
    if not reply:
        raise AIError("AI bo'sh javob qaytardi.")
    reply = _sanitize_reply(reply, config['api_key'])
    if use_cache:
        _cache_set(messages, system_prompt, reply)
    return reply


def chat_stream(messages, system_prompt=None, lang=None, augment=False):
    """AI javobini bo'laklab (streaming) qaytaradigan generator.

    Har bir bo'lak matn (delta) sifatida `yield` qilinadi — frontend javobni
    real vaqtda ko'rsatadi. Kalit sozlanmagan bo'lsa `AIError` ko'taradi.
    To'liq javob keshga saqlanadi; keshda mavjud bo'lsa — bir bo'lakda qaytadi.

    `lang` berilganda tilga mos prompt tanlanadi; `augment=True` bo'lsa
    so'rovga mos bilim bo'laklari (RAG-lite) promptga qo'shiladi.
    """
    if system_prompt is None:
        system_prompt = get_user_system_prompt(lang)
    if augment:
        system_prompt = _augment_with_knowledge(system_prompt, messages, lang=lang)

    config = _get_ai_config()
    if not config['api_key']:
        raise AIError("AI API kaliti sozlanmagan.")

    cached = _cache_get(messages, system_prompt)
    if cached is not None:
        yield cached
        return

    api_base = config['api_base'] or 'https://api.openai.com/v1'
    payload = _build_payload(messages, system_prompt, config)
    payload['stream'] = True
    body = json.dumps(payload).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f"Bearer {config['api_key']}",
    }
    if 'openrouter' in api_base.lower():
        headers['HTTP-Referer'] = 'https://meninguyim.uz'
        headers['X-Title'] = 'Mening Uyim'

    request = urllib.request.Request(
        f"{api_base}/chat/completions",
        data=body,
        headers=headers,
        method='POST',
    )

    timeout = getattr(settings, 'AI_TIMEOUT', 30)
    collected = []
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            for raw_line in response:
                line = raw_line.decode('utf-8', 'ignore').strip()
                if not line or not line.startswith('data:'):
                    continue
                chunk = line[len('data:'):].strip()
                if chunk == '[DONE]':
                    break
                try:
                    obj = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                choices = obj.get('choices') or []
                if not choices:
                    continue
                delta = choices[0].get('delta') or {}
                piece = delta.get('content')
                if piece:
                    collected.append(piece)
                    # Har bir bo'lakni ham himoya maqsadida tozalab beramiz
                    # (model kalitni chiqarib yuborishi mumkin bo'lgan holatga qarshi).
                    yield _sanitize_reply(piece, config['api_key'])
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', 'ignore')[:500]
        logger.warning('AI stream HTTPError %s: %s', exc.code, detail)
        raise AIError(f"AI xizmati {exc.code} xatosi qaytardi.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning('AI stream ulanish xatosi: %s', exc)
        raise AIError("AI xizmatiga ulanib bo'lmadi.") from exc

    full = ''.join(collected).strip()
    if not full:
        raise AIError("AI bo'sh javob qaytardi.")
    _cache_set(messages, system_prompt, _sanitize_reply(full, config['api_key']))


# ── E'lonni soxtalik bo'yicha tahlil qilish (AI Monitoring) ─────
LISTING_ANALYSIS_PROMPT = (
    "Sen ko'chmas mulk e'lonlarini firibgarlik va soxtalik belgilariga ko'ra "
    "tekshiruvchi tajribali tahlilchisan. Senga bitta e'lon ma'lumotlari JSON "
    "ko'rinishida beriladi. E'lonni baholang: juda past/yuqori narx, "
    "chalg'ituvchi yoki umumiy matn, rasm yo'qligi, yangi akkaunt, ishonchsiz "
    "aloqa ma'lumotlari va shunga o'xshash belgilar.\n\n"
    "FAQAT quyidagi JSON formatida javob bering, boshqa hech qanday matn qo'shmang:\n"
    '{"score": <0-100 butun son>, "risk": "low|medium|high", '
    '"reasons": ["<sabab>", "..."], "summary": "<qisqa xulosa o\'zbek tilida>"}\n'
    "score — e'lonning soxta bo'lish ehtimoli (0 — ishonchli, 100 — aniq soxta). "
    "risk — score asosidagi daraja: 0-33 low, 34-66 medium, 67-100 high."
)


def _extract_json(text):
    """AI javobidan JSON obyektni ajratib oladi (```json ...``` to'siqlarini ham)."""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith('```'):
        # ```json ... ``` yoki ``` ... ```
        cleaned = cleaned.strip('`')
        if cleaned.lower().startswith('json'):
            cleaned = cleaned[4:]
    start = cleaned.find('{')
    end = cleaned.rfind('}')
    if start == -1 or end == -1 or end < start:
        return None
    try:
        return json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None


def analyze_listing(details):
    """Bitta e'lonni AI orqali soxtalik belgilari bo'yicha baholaydi.

    Qaytaradi: `{'score': int, 'risk': str, 'reasons': list[str], 'summary': str}`.
    AI mavjud bo'lmasa yoki javob tahlil qilinmasa — `AIError` ko'taradi.
    """
    reply = chat(
        [{'role': 'user', 'content': json.dumps(details, ensure_ascii=False)}],
        system_prompt=LISTING_ANALYSIS_PROMPT,
        use_cache=False,
    )
    parsed = _extract_json(reply)
    if not isinstance(parsed, dict):
        raise AIError("AI javobini tahlil qilib bo'lmadi.")

    try:
        score = int(round(float(parsed.get('score', 0))))
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(100, score))

    risk = str(parsed.get('risk', '')).lower()
    if risk not in ('low', 'medium', 'high'):
        risk = 'low' if score <= 33 else ('medium' if score <= 66 else 'high')

    reasons = parsed.get('reasons')
    if not isinstance(reasons, list):
        reasons = []
    reasons = [str(r) for r in reasons if str(r).strip()][:8]

    summary = str(parsed.get('summary', '') or '').strip()
    return {'score': score, 'risk': risk, 'reasons': reasons, 'summary': summary}
