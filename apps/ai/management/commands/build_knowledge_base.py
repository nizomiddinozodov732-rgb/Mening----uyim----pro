"""Bilim bazasini kod seed'idan yuklaydi va embeddinglarni qayta hisoblaydi.

Ishlatilishi:
    python manage.py build_knowledge_base            # faqat o'zgarganlarni embed qiladi
    python manage.py build_knowledge_base --force     # barchasini qayta embed qiladi

Buyruq idempotent: bir necha marta ishga tushirilsa dublikat yaratmaydi va
o'zgarmagan yozuvlarni qayta embed qilmaydi.
"""
from django.core.management.base import BaseCommand

from ... import embeddings, retriever
from ...knowledge.loader import sync_entries
from ...models import KnowledgeEntry


class Command(BaseCommand):
    help = "AI bilim bazasini seed'dan sinxronlaydi va embeddinglarni hisoblaydi."

    def add_arguments(self, parser):
        parser.add_argument(
            '--force', action='store_true',
            help='Barcha yozuvlar uchun embeddingni qayta hisoblash.',
        )

    def handle(self, *args, **options):
        model = embeddings.current_model()
        self.stdout.write(f"Embedding modeli: {model}")

        stats = sync_entries(
            KnowledgeEntry, embeddings.embed_texts,
            force=options['force'], model=model,
        )
        retriever.invalidate_index()

        self.stdout.write(self.style.SUCCESS(
            "Bilim bazasi yangilandi: "
            f"yangi={stats['created']}, "
            f"yangilangan={stats['updated']}, "
            f"o'zgarmagan={stats['skipped']}, "
            f"nofaol qilingan={stats['deactivated']} "
            f"(jami seed={stats['total']})."
        ))
