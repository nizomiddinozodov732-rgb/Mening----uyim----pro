"""Bilim bazasini boshlang'ich (seed) ma'lumotlar bilan avtomatik to'ldiradi.

Yangi o'rnatishda `migrate` bilim bazasini (uz/ru/en) seed yozuvlari bilan
to'ldiradi — qo'lda buyruq ishga tushirish shart emas (integratsiyani
avtomatlashtirish). Embeddinglar **mahalliy (offline) hashing** usulida
hisoblanadi — tashqi API kaliti talab qilinmaydi va migratsiya tarmoqqa
chiqmaydi. Keyinchalik `manage.py build_knowledge_base` orqali API
embeddinglar bilan yangilash mumkin.
"""
from django.db import migrations


def _local_embed(texts):
    """Faqat mahalliy hashing-embedding (tarmoqqa chiqmaydi)."""
    from apps.ai.embeddings import LOCAL_MODEL_NAME, local_embed

    return [local_embed(text) for text in texts], LOCAL_MODEL_NAME


def seed_knowledge_base(apps, schema_editor):
    KnowledgeEntry = apps.get_model('ai', 'KnowledgeEntry')
    from apps.ai.embeddings import LOCAL_MODEL_NAME
    from apps.ai.knowledge.loader import sync_entries

    sync_entries(KnowledgeEntry, _local_embed, model=LOCAL_MODEL_NAME)


def unseed_knowledge_base(apps, schema_editor):
    KnowledgeEntry = apps.get_model('ai', 'KnowledgeEntry')
    KnowledgeEntry.objects.filter(external_id__isnull=False).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('ai', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_knowledge_base, unseed_knowledge_base),
    ]
