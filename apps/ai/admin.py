from django.contrib import admin

from .models import KnowledgeEntry


@admin.register(KnowledgeEntry)
class KnowledgeEntryAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'lang', 'is_active', 'embedding_model', 'updated_at')
    list_filter = ('category', 'lang', 'is_active', 'embedding_model')
    search_fields = ('title', 'content', 'tags', 'source')
    list_editable = ('is_active',)
    readonly_fields = ('embedding', 'embedding_model', 'content_hash', 'created_at', 'updated_at')
    fieldsets = (
        (None, {
            'fields': ('title', 'content', 'category', 'lang', 'tags', 'source', 'is_active'),
        }),
        ("Vektor (avtomatik)", {
            'fields': ('embedding_model', 'content_hash', 'embedding'),
            'classes': ('collapse',),
        }),
    )
    actions = ('rebuild_embeddings',)

    @admin.action(description='Tanlangan yozuvlar uchun embeddingni qayta hisoblash')
    def rebuild_embeddings(self, request, queryset):
        from .knowledge.loader import reembed_entries

        count = reembed_entries(queryset)
        self.message_user(request, f'{count} ta yozuv uchun embedding qayta hisoblandi.')
