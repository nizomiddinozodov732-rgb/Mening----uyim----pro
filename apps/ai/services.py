"""OpenAI-mos Chat Completions API bilan ishlash.

Qo'shimcha kutubxona (requests/httpx) o'rnatmaslik uchun stdlib `urllib`
ishlatiladi. Provider (DeepSeek, Groq, OpenRouter, OpenAI va h.k.) va model
`.env` dagi `AI_API_BASE`, `AI_MODEL`, `AI_API_KEY` orqali yoki
superadmin panelidagi `AIApiConfig` modeli orqali sozlanadi.
"""
import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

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


def chat(messages, system_prompt=None):
    """AI'dan javob oladi. Xatolikda `AIError` ko'taradi."""
    if system_prompt is None:
        system_prompt = USER_SYSTEM_PROMPT

    config = _get_ai_config()
    if not config['api_key']:
        raise AIError("AI API kaliti sozlanmagan.")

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
    return _sanitize_reply(reply, config['api_key'])
