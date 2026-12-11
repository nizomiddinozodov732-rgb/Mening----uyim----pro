from django.db import models


class KnowledgeEntry(models.Model):
    """AI yordamchi bilim bazasidagi bitta bo'lak (fakt, qo'llanma, xizmat).

    Har bir yozuv `embedding` (vektor) saqlaydi — AI javob berishda so'rovga
    eng mos bo'laklarni kosinus o'xshashligi bo'yicha topib, system promptga
    qo'shadi (RAG-lite). Yozuvlar kod seed'idan (management buyrug'i) yoki
    admin panel orqali qo'lda to'ldiriladi.
    """

    LANG_CHOICES = [
        ('uz', "O'zbekcha"),
        ('ru', 'Русский'),
        ('en', 'English'),
        ('any', 'Barcha tillar'),
    ]
    CATEGORY_CHOICES = [
        ('pricing', 'Narxlar'),
        ('market', 'Bozor'),
        ('construction', 'Qurilish'),
        ('materials', 'Materiallar'),
        ('renovation', "Ta'mirlash"),
        ('finance', 'Moliya / Ipoteka'),
        ('legal', 'Huquqiy'),
        ('tax', 'Soliqlar'),
        ('safety', 'Xavfsizlik'),
        ('platform', 'Platformadan foydalanish'),
    ]

    # Kod seed'idan kelgan yozuvlar uchun barqaror kalit (masalan "price-factors:uz").
    # Admin orqali qo'lda qo'shilgan yozuvlarda bo'sh bo'lishi mumkin.
    external_id = models.CharField(max_length=160, unique=True, null=True, blank=True)
    title = models.CharField(max_length=200)
    content = models.TextField()
    category = models.CharField(
        max_length=30, choices=CATEGORY_CHOICES, default='platform', db_index=True,
    )
    tags = models.JSONField(default=list, blank=True)
    lang = models.CharField(max_length=5, choices=LANG_CHOICES, default='any', db_index=True)
    source = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    # Vektor va meta-ma'lumot (management buyrug'i/admin tomonidan to'ldiriladi).
    embedding = models.JSONField(default=list, blank=True)
    embedding_model = models.CharField(max_length=80, blank=True)
    content_hash = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Bilim bo'lagi"
        verbose_name_plural = 'Bilim bazasi'
        ordering = ['category', 'lang', 'id']
        indexes = [
            models.Index(fields=['is_active', 'lang']),
            models.Index(fields=['category']),
        ]

    def __str__(self):
        return f"[{self.category}/{self.lang}] {self.title}"
