"""Bilim bazasini kod seed'idan bazaga sinxronlash va embeddinglarni hisoblash.

Bu modul ataylab modelni tashqaridan (`KnowledgeEntry` klassi) qabul qiladi —
shu tariqa uni `manage.py` buyrug'ida ham, ma'lumotlar migratsiyasida ham
(`apps.get_model` orqali) ishlatish mumkin.
"""
import hashlib

# Bilim bazasi qo'llab-quvvatlaydigan tillar (seed shu tillarga yoyiladi).
LANGS = ('uz', 'ru', 'en')


def iter_seed_entries():
    """`entries.KB_ENTRIES`ni har til uchun alohida yozuvga yoyadi."""
    from .entries import KB_ENTRIES

    for item in KB_ENTRIES:
        for lang in LANGS:
            title = (item.get('title') or {}).get(lang)
            content = (item.get('content') or {}).get(lang)
            if not title or not content:
                continue
            yield {
                'external_id': f"{item['key']}:{lang}",
                'title': title,
                'content': content,
                'category': item.get('category', 'platform'),
                'tags': item.get('tags', []),
                'lang': lang,
                'source': item.get('source', ''),
            }


def _content_hash(title, content):
    raw = f'{title}\u0000{content}'.encode('utf-8')
    return hashlib.sha1(raw).hexdigest()


def _embedding_text(title, content):
    return f'{title}. {content}'


def sync_entries(KnowledgeEntry, embed_fn, force=False, model=None):
    """Seed yozuvlarni (upsert) bazaga yozadi va kerak bo'lsa embeddingni hisoblaydi.

    `embed_fn` — `(texts) -> (vektorlar, model_nomi)`. O'zgarmagan yozuvlar
    (bir xil `content_hash` va mavjud embedding) qayta embed qilinmaydi.
    `model` berilganda, embedding modeli o'zgargan yozuvlar ham qayta
    hisoblanadi (masalan, offline algoritm versiyasi ko'tarilganda).
    Seed'da yo'q bo'lib qolgan yozuvlar (external_id bo'yicha) nofaol qilinadi.

    Qaytaradi: statistika lug'ati.
    """
    created = updated = skipped = 0
    seen = []

    for data in iter_seed_entries():
        external_id = data['external_id']
        seen.append(external_id)
        new_hash = _content_hash(data['title'], data['content'])

        entry = KnowledgeEntry.objects.filter(external_id=external_id).first()
        is_new = entry is None
        if is_new:
            entry = KnowledgeEntry(external_id=external_id)

        changed = (
            is_new
            or force
            or entry.content_hash != new_hash
            or not entry.embedding
            or (model is not None and entry.embedding_model != model)
        )

        entry.title = data['title']
        entry.content = data['content']
        entry.category = data['category']
        entry.tags = data['tags']
        entry.lang = data['lang']
        entry.source = data['source']
        entry.is_active = True

        if changed:
            vectors, model = embed_fn([_embedding_text(data['title'], data['content'])])
            entry.embedding = vectors[0]
            entry.embedding_model = model

        entry.content_hash = new_hash
        entry.save()

        if is_new:
            created += 1
        elif changed:
            updated += 1
        else:
            skipped += 1

    deactivated = (
        KnowledgeEntry.objects
        .filter(external_id__isnull=False, is_active=True)
        .exclude(external_id__in=seen)
        .update(is_active=False)
    )

    return {
        'created': created,
        'updated': updated,
        'skipped': skipped,
        'deactivated': deactivated,
        'total': len(seen),
    }


def reembed_entries(queryset):
    """Berilgan yozuvlar uchun embeddingni (joriy model bilan) qayta hisoblaydi.

    Admin panelning «embeddingni qayta hisoblash» amali uchun.
    """
    from .. import embeddings

    entries = list(queryset)
    if not entries:
        return 0
    texts = [_embedding_text(entry.title, entry.content) for entry in entries]
    vectors, model = embeddings.embed_texts(texts)
    for entry, vector in zip(entries, vectors):
        entry.embedding = vector
        entry.embedding_model = model
        entry.content_hash = _content_hash(entry.title, entry.content)
        entry.save(update_fields=['embedding', 'embedding_model', 'content_hash'])

    from .. import retriever
    retriever.invalidate_index()
    return len(entries)
