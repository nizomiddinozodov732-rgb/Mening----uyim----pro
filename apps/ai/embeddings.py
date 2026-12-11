"""AI bilim bazasi uchun matn embeddinglari (vektorlashtirish).

Ikki rejim qo'llab-quvvatlanadi:

1. **API rejimi** — `AI_EMBEDDING_MODEL` berilganda OpenAI-mos `/embeddings`
   endpoint chaqiriladi (yuqori sifatli semantik vektorlar).
2. **Mahalliy (offline) rejim** — tashqi kalit/limit bo'lmasa yoki API
   xatolik bersa, "hashing" (feature hashing) usulida deterministik vektor
   hisoblanadi. Test va ishlamay qolish (fallback) holatlari uchun ishonchli.

Ikkala rejimda ham vektorlar L2-normalizatsiya qilinadi — shu sababli
o'xshashlikni oddiy skalyar ko'paytma (kosinus) bilan hisoblash mumkin.
"""
import hashlib
import json
import logging
import math
import re
import urllib.error
import urllib.request
from collections import Counter

from django.conf import settings

logger = logging.getLogger(__name__)

# Mahalliy model nomi (bazadagi `embedding_model` bilan solishtiriladi).
# Algoritm o'zgarganda versiya ko'tariladi — mavjud embeddinglar qayta
# hisoblanadi (`build_knowledge_base`).
LOCAL_MODEL_NAME = 'local-hashing-v2'

# Eng ko'p uchraydigan to'xtatuvchi so'zlar (uz/ru/en) — qidiruv sifatini oshiradi.
_STOPWORDS = frozenset({
    # uz
    "va", "yoki", "bilan", "uchun", "ham", "bu", "shu", "men", "siz", "biz",
    "nima", "qanday", "qanaqa", "kerak", "bor", "yoq", "edi", "ekan", "the",
    # ru
    "и", "или", "для", "это", "что", "как", "мне", "нам", "он", "она", "они",
    "не", "но", "в", "на", "с", "по", "из", "к", "от", "до", "у", "же",
    # en
    "and", "or", "the", "a", "an", "is", "are", "was", "were", "for", "to",
    "of", "in", "on", "at", "it", "this", "that", "with", "how", "what",
    "can", "you", "i", "we", "my", "me", "do", "does", "please",
})

_TOKEN_RE = re.compile(r"[0-9a-zа-яёўқғҳ]+", re.IGNORECASE)


def _tokenize(text):
    """Matnni belgilarga ajratadi: so'z (unigram) + ibora (bigram) + belgi n-gram.

    Belgi n-gramlar (4 ta belgi) o'zbek/rus tillaridagi qo'shimchalar va so'z
    shakllariga (masalan, "narxi" va "narxlari") chidamli moslikni ta'minlaydi —
    kalitsiz (offline) rejimda qidiruv sifatini sezilarli oshiradi.
    """
    if not text:
        return []
    raw = _TOKEN_RE.findall(text.lower())
    words = [tok for tok in raw if len(tok) >= 2 and tok not in _STOPWORDS]
    # bigramlar — ibora mosligini yaxshilaydi.
    bigrams = [f'{words[i]}_{words[i + 1]}' for i in range(len(words) - 1)]
    # belgi 4-gramlar — morfologik moslik.
    joined = ' ' + ' '.join(words) + ' '
    grams = [
        joined[i:i + 4]
        for i in range(len(joined) - 3)
        if ' ' not in joined[i:i + 4]
    ]
    return words + bigrams + grams


def _l2(vec):
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 0:
        return vec
    return [v / norm for v in vec]


def current_model():
    """Joriy embedding modeli nomi (sozlanmagan bo'lsa — mahalliy)."""
    configured = (getattr(settings, 'AI_EMBEDDING_MODEL', '') or '').strip()
    return configured or LOCAL_MODEL_NAME


def local_embed(text, dim=None):
    """Mahalliy (offline) hashing-embedding. Deterministik va kalitsiz ishlaydi.

    Har bir belgi musbat og'irlik oladi (sign yo'q) — bu mos keladigan matnlar
    orasidagi kosinus o'xshashligini barqaror oshiradi va xesh to'qnashuvlarini
    yumshatadi.
    """
    dim = dim or getattr(settings, 'AI_EMBEDDING_DIM', 512) or 512
    vec = [0.0] * dim
    counts = Counter(_tokenize(text))
    for token, count in counts.items():
        digest = hashlib.blake2b(token.encode('utf-8'), digest_size=8).digest()
        index = int.from_bytes(digest, 'big') % dim
        # sublinear term frequency (1 + log(tf)) — tez-tez takrorlanishni yumshatadi.
        vec[index] += 1.0 + math.log(count)
    return _l2(vec)


def _api_embed(texts, model):
    """OpenAI-mos `/embeddings` orqali vektor oladi. Xatolikda — `None`."""
    from . import services  # mahalliy import: aylanma bog'lanishdan qochish uchun

    try:
        config = services._get_ai_config()
    except Exception:
        logger.debug('Embedding uchun AI konfiguratsiyasini olishda xatolik', exc_info=True)
        return None

    api_key = config.get('api_key') or ''
    base = (
        getattr(settings, 'AI_EMBEDDING_BASE', '') or config.get('api_base') or ''
    ).rstrip('/')
    if not api_key or not base:
        return None

    payload = json.dumps({'model': model, 'input': list(texts)}).encode('utf-8')
    request = urllib.request.Request(
        f'{base}/embeddings',
        data=payload,
        headers={
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {api_key}',
        },
        method='POST',
    )
    timeout = getattr(settings, 'AI_TIMEOUT', 30)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode('utf-8'))
    except Exception as exc:
        logger.warning('Embedding API chaqiruvida xatolik: %s', exc)
        return None

    items = data.get('data') or []
    vectors = []
    for item in items:
        vector = item.get('embedding') if isinstance(item, dict) else None
        if not isinstance(vector, list):
            return None
        vectors.append(_l2([float(x) for x in vector]))
    if len(vectors) != len(texts):
        return None
    return vectors


def embed_texts(texts, model=None):
    """Matnlar ro'yxatini vektorga o'giradi.

    Qaytaradi: `(vektorlar, ishlatilgan_model_nomi)`. API ishlamasa — jimgina
    mahalliy modelga qaytadi (model nomi ham mos ravishda qaytariladi).
    """
    texts = list(texts)
    model = (model or '').strip() or current_model()
    if model != LOCAL_MODEL_NAME:
        vectors = _api_embed(texts, model)
        if vectors is not None:
            return vectors, model
        logger.warning('Embedding API javob bermadi — mahalliy modelga qaytamiz.')
    return [local_embed(text) for text in texts], LOCAL_MODEL_NAME


def embed_text(text, model=None):
    """Bitta matn uchun vektor. Qaytaradi: `(vektor, model_nomi)`."""
    vectors, used_model = embed_texts([text], model=model)
    return vectors[0], used_model
