"""Bilim bazasidan so'rovga eng mos bo'laklarni topish (vektor o'xshashlik).

Indeks (vektorlar) Django keshida saqlanadi; baza o'zgarganda
`invalidate_index()` chaqiriladi. Kichik hajmdagi domen bazasi uchun
kosinus o'xshashligini Python'da hisoblash tez va arzon.
"""
import logging
import math

from django.conf import settings
from django.core.cache import cache

from . import embeddings
from .models import KnowledgeEntry

logger = logging.getLogger(__name__)

_INDEX_KEY = 'ai:kb:index'
_VERSION_KEY = 'ai:kb:version'


def _version():
    return cache.get(_VERSION_KEY, 0)


def invalidate_index():
    """Indeksni majburan yangilashga majburlaydi (baza o'zgarganda)."""
    try:
        cache.set(_VERSION_KEY, _version() + 1, None)
    except Exception:
        logger.debug('Bilim bazasi indeks versiyasini oshirishda xatolik', exc_info=True)


def _active_models():
    """Bazadagi mavjud embedding modellari (kamida bitta aktiv yozuvda)."""
    try:
        return list(
            KnowledgeEntry.objects.filter(is_active=True)
            .exclude(embedding_model='')
            .values_list('embedding_model', flat=True)
            .distinct()
        )
    except Exception:
        logger.debug('Embedding modellarini aniqlashda xatolik', exc_info=True)
        return []


def resolve_model():
    """Qaysi model vektorlari bo'yicha qidirishni aniqlaydi.

    Joriy sozlangan model mavjud bo'lsa — o'sha; aks holda bazadagi birinchi
    mavjud model (masalan, migratsiya mahalliy model bilan to'ldirgan bo'lsa).
    Shu tariqa embedding konfiguratsiyasi o'zgarganda ham qidiruv ishlayveradi.
    """
    configured = embeddings.current_model()
    models = _active_models()
    if configured in models:
        return configured
    if models:
        return models[0]
    return configured


def _load_index(model):
    rows = (
        KnowledgeEntry.objects.filter(is_active=True, embedding_model=model)
        .values('id', 'title', 'content', 'category', 'lang', 'embedding')
    )
    index = []
    for row in rows:
        vector = row['embedding']
        if not vector:
            continue
        index.append({
            'id': row['id'],
            'title': row['title'],
            'content': row['content'],
            'category': row['category'],
            'lang': row['lang'],
            'embedding': vector,
        })
    return index


def get_index(model):
    """Berilgan model uchun indeksni (keshlangan) qaytaradi."""
    key = f'{_INDEX_KEY}:{_version()}:{model}'
    index = cache.get(key)
    if index is None:
        try:
            index = _load_index(model)
        except Exception:
            logger.debug('Bilim bazasi indeksini yuklashda xatolik', exc_info=True)
            index = []
        ttl = getattr(settings, 'AI_KB_INDEX_TTL', 300) or 300
        try:
            cache.set(key, index, ttl)
        except Exception:
            logger.debug('Bilim bazasi indeksini keshlashda xatolik', exc_info=True)
    return index


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = norm_a = norm_b = 0.0
    for x, y in zip(a, b):
        dot += x * y
        norm_a += x * x
        norm_b += y * y
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / math.sqrt(norm_a * norm_b)


def search(query, lang=None, top_k=None, min_score=0.12):
    """So'rovga mos bilim bo'laklarini o'xshashlik bo'yicha qaytaradi.

    `lang` berilganda faqat shu tilga mos (yoki `any`) yozuvlar ko'rib chiqiladi.
    """
    if not query or not query.strip():
        return []
    if not getattr(settings, 'AI_KB_ENABLED', True):
        return []

    model = resolve_model()
    index = get_index(model)
    if not index:
        return []

    if top_k is None:
        top_k = getattr(settings, 'AI_KB_TOP_K', 4) or 4

    try:
        query_vector, _ = embeddings.embed_text(query, model=model)
    except Exception:
        logger.debug('So\'rovni vektorlashtirishda xatolik', exc_info=True)
        return []

    scored = []
    for entry in index:
        if lang and entry['lang'] not in ('any', lang):
            continue
        score = _cosine(query_vector, entry['embedding'])
        if score >= min_score:
            scored.append((score, entry))

    scored.sort(key=lambda item: item[0], reverse=True)

    results = []
    for score, entry in scored[:top_k]:
        results.append({
            'id': entry['id'],
            'title': entry['title'],
            'content': entry['content'],
            'category': entry['category'],
            'lang': entry['lang'],
            'score': round(score, 4),
        })
    return results
