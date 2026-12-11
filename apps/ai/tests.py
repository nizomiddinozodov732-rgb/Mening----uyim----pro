"""Funksional regressiya testlari — ai (AI yordamchi) moduli."""
import json
import math
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from . import embeddings, retriever, services
from .knowledge.loader import sync_entries
from .models import KnowledgeEntry

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'
CHAT_URL = '/api/v1/ai/chat/'
ADMIN_CHAT_URL = '/api/v1/ai/admin-chat/'


class _FakeHttpResponse:
    """`urllib.request.urlopen` natijasini taqlid qiladi (kontekst + iteratsiya)."""

    def __init__(self, body=b'', lines=None):
        self._body = body
        self._lines = lines or []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, *args):
        return self._body

    def __iter__(self):
        return iter(self._lines)


def _json_body(content):
    return json.dumps({'choices': [{'message': {'content': content}}]}).encode('utf-8')


def _sse_lines(pieces):
    lines = []
    for piece in pieces:
        lines.append(
            f'data: {json.dumps({"choices": [{"delta": {"content": piece}}]})}\n'.encode()
        )
        lines.append(b'\n')
    lines.append(b'data: [DONE]\n')
    return lines


class AIChatViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_returns_503_when_not_configured(self):
        with override_settings(AI_ENABLED=False):
            resp = self.client.post(
                CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
            )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_not_configured')

    def test_requires_messages(self):
        resp = self.client.post(CHAT_URL, {}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_last_message_must_be_from_user(self):
        resp = self.client.post(CHAT_URL, {
            'messages': [{'role': 'assistant', 'content': 'Salom'}],
        }, format='json')
        self.assertEqual(resp.status_code, 400)

    @override_settings(AI_ENABLED=True, AI_MODEL='test-model')
    @patch('apps.ai.views.services.chat', return_value="Salom! Qanday yordam beray?")
    def test_returns_ai_reply(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['reply'], "Salom! Qanday yordam beray?")
        self.assertEqual(resp.json()['model'], 'test-model')
        mocked_chat.assert_called_once()

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.views.services.chat', side_effect=services.AIError('boom'))
    def test_returns_503_on_ai_error(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_error')


class AdminAIChatViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='oddiy', password=PASSWORD)
        self.admin = User.objects.create_user(
            username='boshliq', password=PASSWORD, is_admin=True,
        )

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_requires_authentication(self):
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 401)

    def test_rejects_non_admin(self):
        self.authenticate(self.user)
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 403)

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.views.services.chat', return_value='Tahlil tayyor')
    def test_admin_gets_reply(self, mocked_chat):
        self.authenticate(self.admin)
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Tahlil qil'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['reply'], 'Tahlil tayyor')


class AIServiceTests(TestCase):
    def test_is_configured_reflects_settings(self):
        with override_settings(AI_ENABLED=True):
            self.assertTrue(services.is_configured())
        with override_settings(AI_ENABLED=False):
            self.assertFalse(services.is_configured())

    def test_chat_raises_when_not_configured(self):
        with override_settings(AI_ENABLED=False):
            with self.assertRaises(services.AIError):
                services.chat([{'role': 'user', 'content': 'Salom'}])

    @override_settings(AI_ENABLED=True, AI_MAX_HISTORY=3)
    def test_payload_limits_history_and_prepends_system_prompt(self):
        messages = [{'role': 'user', 'content': f'x{i}'} for i in range(10)]
        payload = services._build_payload(messages, 'SYS')
        self.assertEqual(payload['messages'][0], {'role': 'system', 'content': 'SYS'})
        # system + oxirgi 3 ta xabar
        self.assertEqual(len(payload['messages']), 4)
        self.assertEqual(payload['messages'][-1]['content'], 'x9')


    def test_sanitize_reply_removes_secrets(self):
        with override_settings(SECRET_KEY='super-secret-django-key-123'):
            cleaned = services._sanitize_reply(
                'Kalit: sk-or-test-key va super-secret-django-key-123',
                'sk-or-test-key',
            )
            self.assertNotIn('sk-or-test-key', cleaned)
            self.assertNotIn('super-secret-django-key-123', cleaned)


class AICacheTests(TestCase):
    """Bir xil savol qayta yuborilganda AI'ga emas, keshga murojaat qilinishi kerak."""

    def setUp(self):
        cache.clear()

    @override_settings(AI_ENABLED=True, AI_CACHE_TTL=3600)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_chat_reuses_cached_reply(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(body=_json_body('Salom!'))
        messages = [{'role': 'user', 'content': 'Salom'}]

        first = services.chat(messages)
        second = services.chat(messages)

        self.assertEqual(first, 'Salom!')
        self.assertEqual(second, 'Salom!')
        # Ikkinchi marta AI'ga murojaat qilinmaydi (keshdan olinadi).
        self.assertEqual(mock_urlopen.call_count, 1)

    @override_settings(AI_ENABLED=True, AI_CACHE_TTL=0)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_cache_disabled_hits_ai_every_time(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(body=_json_body('Salom!'))
        messages = [{'role': 'user', 'content': 'Salom'}]

        services.chat(messages)
        services.chat(messages)

        self.assertEqual(mock_urlopen.call_count, 2)

    @override_settings(AI_ENABLED=True, AI_CACHE_TTL=3600)
    def test_cache_helpers_roundtrip(self):
        messages = [{'role': 'user', 'content': 'x'}]
        self.assertIsNone(services._cache_get(messages, 'SYS'))
        services._cache_set(messages, 'SYS', 'javob')
        self.assertEqual(services._cache_get(messages, 'SYS'), 'javob')


class AIStreamServiceTests(TestCase):
    """`chat_stream` — AI javobini bo'laklab (streaming) qaytarishi kerak."""

    def setUp(self):
        cache.clear()

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_yields_each_delta(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(lines=_sse_lines(['Salom', ' dunyo']))
        pieces = list(services.chat_stream([{'role': 'user', 'content': 'hi'}]))
        self.assertEqual(pieces, ['Salom', ' dunyo'])

    @override_settings(AI_ENABLED=True, AI_CACHE_TTL=3600)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_full_reply_is_cached(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(lines=_sse_lines(['Salom', ' dunyo']))
        messages = [{'role': 'user', 'content': 'hi'}]

        list(services.chat_stream(messages))
        second = list(services.chat_stream(messages))

        # Ikkinchi chaqiruvda AI'ga murojaat yo'q — keshdan bir bo'lakda qaytadi.
        self.assertEqual(second, ['Salom dunyo'])
        self.assertEqual(mock_urlopen.call_count, 1)

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_empty_stream_raises(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(lines=[b'data: [DONE]\n'])
        with self.assertRaises(services.AIError):
            list(services.chat_stream([{'role': 'user', 'content': 'hi'}]))


class AIStreamViewTests(TestCase):
    """SSE oqimi (`?stream=1`) orqali javob qaytarilishi kerak."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.urllib.request.urlopen')
    def test_stream_endpoint_emits_sse(self, mock_urlopen):
        mock_urlopen.return_value = _FakeHttpResponse(lines=_sse_lines(['Salom', ' dunyo']))
        resp = self.client.post(
            CHAT_URL,
            {'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True},
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'text/event-stream')

        body = b''.join(resp.streaming_content).decode('utf-8')
        self.assertIn('"type": "start"', body)
        self.assertIn('"content": "Salom"', body)
        self.assertIn('"content": " dunyo"', body)
        self.assertIn('"type": "done"', body)

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.views.services.chat_stream')
    def test_stream_reports_error_event(self, mock_chat_stream):
        def _boom(*args, **kwargs):
            raise services.AIError('boom')
            yield  # pragma: no cover

        mock_chat_stream.side_effect = _boom
        resp = self.client.post(
            CHAT_URL,
            {'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True},
            format='json',
        )
        body = b''.join(resp.streaming_content).decode('utf-8')
        self.assertIn('"type": "error"', body)
        self.assertIn('boom', body)

    @override_settings(AI_ENABLED=False)
    def test_stream_returns_503_when_not_configured(self):
        resp = self.client.post(
            CHAT_URL,
            {'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True},
            format='json',
        )
        self.assertEqual(resp.status_code, 503)


class AnalyzeListingTests(TestCase):
    """E'lonni soxtalik bo'yicha AI tahlil qilish."""

    def test_extract_json_plain(self):
        self.assertEqual(services._extract_json('{"score": 80}'), {'score': 80})

    def test_extract_json_fenced(self):
        text = 'Mana natija:\n```json\n{"score": 10, "risk": "low"}\n```'
        self.assertEqual(
            services._extract_json(text), {'score': 10, 'risk': 'low'},
        )

    def test_extract_json_invalid_returns_none(self):
        self.assertIsNone(services._extract_json('salom, JSON yo\'q'))

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.chat')
    def test_analyze_listing_clamps_and_validates(self, mock_chat):
        mock_chat.return_value = json.dumps({
            'score': 150, 'risk': 'banana',
            'reasons': ['juda past narx', '', 'rasm yo\'q'],
            'summary': 'shubhali',
        })
        result = services.analyze_listing({'title': 'Uy'})
        self.assertEqual(result['score'], 100)
        self.assertEqual(result['risk'], 'high')
        self.assertEqual(result['reasons'], ['juda past narx', 'rasm yo\'q'])
        self.assertEqual(result['summary'], 'shubhali')

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.chat', return_value='JSON emas')
    def test_analyze_listing_raises_on_bad_reply(self, mock_chat):
        with self.assertRaises(services.AIError):
            services.analyze_listing({'title': 'Uy'})


# ── Bilim bazasi (RAG-lite) testlari ────────────────────────────
def _local_embed_fn(texts):
    """Testlar uchun tarmoqsiz embedding funksiyasi (mahalliy model)."""
    return [embeddings.local_embed(text) for text in texts], embeddings.LOCAL_MODEL_NAME


class EmbeddingsTests(TestCase):
    """Mahalliy (offline) embedding — deterministik va normallashtirilgan."""

    def test_local_embed_is_deterministic(self):
        a = embeddings.local_embed('Toshkentda kvartira narxlari')
        b = embeddings.local_embed('Toshkentda kvartira narxlari')
        self.assertEqual(a, b)

    def test_local_embed_is_l2_normalized(self):
        vec = embeddings.local_embed('Kadastr raqamini tekshirish')
        self.assertEqual(len(vec), settings.AI_EMBEDDING_DIM)
        norm = math.sqrt(sum(v * v for v in vec))
        self.assertAlmostEqual(norm, 1.0, places=6)

    def test_empty_text_gives_zero_vector(self):
        vec = embeddings.local_embed('')
        self.assertTrue(all(v == 0.0 for v in vec))

    def test_similar_texts_are_closer_than_unrelated(self):
        base = embeddings.local_embed('kvartira narxi Toshkent')
        similar = embeddings.local_embed('Toshkentda kvartira narxlari qanday')
        other = embeddings.local_embed('sement va gisht narxi')

        def dot(x, y):
            return sum(a * b for a, b in zip(x, y))

        self.assertGreater(dot(base, similar), dot(base, other))

    def test_embed_texts_falls_back_to_local(self):
        # API model sozlangan bo'lsa ham kalit yo'q — mahalliy modelga qaytadi.
        with override_settings(AI_EMBEDDING_MODEL='text-embedding-3-small'):
            vectors, model = embeddings.embed_texts(['salom'])
        self.assertEqual(model, embeddings.LOCAL_MODEL_NAME)
        self.assertEqual(len(vectors), 1)

    def test_current_model_defaults_to_local(self):
        with override_settings(AI_EMBEDDING_MODEL=''):
            self.assertEqual(embeddings.current_model(), embeddings.LOCAL_MODEL_NAME)


class RetrieverTests(TestCase):
    """Vektor qidiruv — mos bo'lakni topish, til filtri va min_score."""

    def setUp(self):
        cache.clear()
        # Migratsiya seed'i (0002) test bazasida ham yozuvlar yaratadi —
        # izolyatsiya uchun tozalab, faqat kerakli yozuvlarni qo'shamiz.
        KnowledgeEntry.objects.all().delete()
        self.uz_flat = KnowledgeEntry.objects.create(
            external_id='t-flat:uz', lang='uz', category='pricing',
            title='Toshkentda kvartira narxlari',
            content='Toshkentda kvartira narxlari tuman va maydonga qarab farq qiladi.',
            embedding=embeddings.local_embed(
                'Toshkentda kvartira narxlari. Toshkentda kvartira narxlari tuman va maydonga qarab farq qiladi.'
            ),
            embedding_model=embeddings.LOCAL_MODEL_NAME,
        )
        self.uz_legal = KnowledgeEntry.objects.create(
            external_id='t-legal:uz', lang='uz', category='legal',
            title='Kadastr raqami va uni tekshirish',
            content='Kadastr raqamini davlat xizmatlari portali orqali tekshirish mumkin.',
            embedding=embeddings.local_embed(
                'Kadastr raqami va uni tekshirish. Kadastr raqamini davlat xizmatlari portali orqali tekshirish mumkin.'
            ),
            embedding_model=embeddings.LOCAL_MODEL_NAME,
        )
        self.ru_materials = KnowledgeEntry.objects.create(
            external_id='t-mat:ru', lang='ru', category='materials',
            title='Основные стройматериалы и цены',
            content='Семент, кирпич, арматура и их ориентировочные цены.',
            embedding=embeddings.local_embed(
                'Основные стройматериалы и цены. Семент, кирпич, арматура и их ориентировочные цены.'
            ),
            embedding_model=embeddings.LOCAL_MODEL_NAME,
        )
        retriever.invalidate_index()

    def test_search_finds_relevant_entry(self):
        results = retriever.search('kvartira narxi Toshkent', lang='uz')
        self.assertTrue(results)
        self.assertEqual(results[0]['id'], self.uz_flat.id)

    def test_search_respects_lang_filter(self):
        uz = retriever.search('kvartira narxi Toshkent', lang='uz')
        self.assertTrue(all(r['lang'] in ('any', 'uz') for r in uz))
        ru = retriever.search('стройматериалы цены', lang='ru')
        self.assertTrue(all(r['lang'] in ('any', 'ru') for r in ru))
        self.assertIn(self.ru_materials.id, [r['id'] for r in ru])

    def test_search_respects_min_score(self):
        self.assertEqual(retriever.search('kvartira narxi', min_score=0.999), [])

    def test_search_empty_query_returns_empty(self):
        self.assertEqual(retriever.search('   '), [])

    def test_search_disabled_returns_empty(self):
        with override_settings(AI_KB_ENABLED=False):
            self.assertEqual(retriever.search('kvartira narxi'), [])

    def test_resolve_model_prefers_available_model(self):
        # Sozlangan model bazada bo'lmasa — bazadagi mavjud modelga qaytadi.
        with override_settings(AI_EMBEDDING_MODEL='nonexistent-model'):
            self.assertEqual(retriever.resolve_model(), embeddings.LOCAL_MODEL_NAME)


class KnowledgeLoaderTests(TestCase):
    """`sync_entries` — idempotent upsert va embeddingni aqlli qayta hisoblash."""

    def setUp(self):
        cache.clear()
        # Migratsiya seed'i oldindan yuklagan — toza holatdan boshlaymiz.
        KnowledgeEntry.objects.all().delete()

    def test_first_sync_creates_all_seed_entries(self):
        stats = sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        self.assertGreater(stats['total'], 0)
        self.assertEqual(stats['created'], stats['total'])
        self.assertEqual(stats['updated'], 0)
        self.assertEqual(stats['skipped'], 0)
        self.assertEqual(KnowledgeEntry.objects.count(), stats['total'])
        # Har bir yozuv embedding bilan to'ldirilgan bo'lishi kerak.
        self.assertFalse(KnowledgeEntry.objects.filter(embedding=[]).exists())

    def test_second_sync_skips_unchanged(self):
        sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        stats = sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        self.assertEqual(stats['created'], 0)
        self.assertEqual(stats['updated'], 0)
        self.assertEqual(stats['skipped'], stats['total'])

    def test_model_change_triggers_reembed(self):
        sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        # Embedding modeli o'zgarganini taqlid qilamiz (masalan, offline v1→v2).
        KnowledgeEntry.objects.update(embedding_model='old-model')
        stats = sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        self.assertEqual(stats['created'], 0)
        self.assertEqual(stats['updated'], stats['total'])
        self.assertEqual(
            KnowledgeEntry.objects.filter(embedding_model=embeddings.LOCAL_MODEL_NAME).count(),
            stats['total'],
        )

    def test_force_reembeds_everything(self):
        sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        stats = sync_entries(
            KnowledgeEntry, _local_embed_fn, force=True, model=embeddings.LOCAL_MODEL_NAME,
        )
        self.assertEqual(stats['updated'], stats['total'])

    def test_removed_seed_entry_is_deactivated(self):
        sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        ghost = KnowledgeEntry.objects.create(
            external_id='ghost:uz', title='Eski', content='eski', lang='uz',
        )
        stats = sync_entries(KnowledgeEntry, _local_embed_fn, model=embeddings.LOCAL_MODEL_NAME)
        self.assertEqual(stats['deactivated'], 1)
        ghost.refresh_from_db()
        self.assertFalse(ghost.is_active)


class BuildKnowledgeBaseCommandTests(TestCase):
    """`build_knowledge_base` buyrug'i — seed'ni yuklaydi va indeksni yangilaydi."""

    def setUp(self):
        cache.clear()
        # Migratsiya seed'i oldindan yuklagan — buyruqning o'zi to'ldirishini tekshiramiz.
        KnowledgeEntry.objects.all().delete()

    def test_command_populates_knowledge_base(self):
        call_command('build_knowledge_base')
        self.assertGreater(KnowledgeEntry.objects.filter(is_active=True).count(), 0)

    def test_command_is_idempotent(self):
        call_command('build_knowledge_base')
        count = KnowledgeEntry.objects.count()
        call_command('build_knowledge_base')
        self.assertEqual(KnowledgeEntry.objects.count(), count)


class KnowledgeAugmentTests(TestCase):
    """`_augment_with_knowledge` — mos bo'laklarni system promptga qo'shadi."""

    def test_augment_appends_hits(self):
        fake_hits = [{'id': 1, 'title': 'Kvartira narxlari', 'content': 'Toshkentda ...',
                      'category': 'pricing', 'lang': 'uz', 'score': 0.5}]
        with override_settings(AI_KB_ENABLED=True):
            with patch('apps.ai.retriever.search', return_value=fake_hits) as mocked:
                prompt = services._augment_with_knowledge(
                    'ASOSIY PROMPT', [{'role': 'user', 'content': 'kvartira narxi'}], lang='uz',
                )
        mocked.assert_called_once()
        self.assertIn('ASOSIY PROMPT', prompt)
        self.assertIn('Kvartira narxlari', prompt)

    def test_augment_noop_when_disabled(self):
        with override_settings(AI_KB_ENABLED=False):
            with patch('apps.ai.retriever.search') as mocked:
                prompt = services._augment_with_knowledge(
                    'ASOSIY PROMPT', [{'role': 'user', 'content': 'kvartira narxi'}], lang='uz',
                )
        mocked.assert_not_called()
        self.assertEqual(prompt, 'ASOSIY PROMPT')

    def test_augment_noop_without_user_message(self):
        with override_settings(AI_KB_ENABLED=True):
            with patch('apps.ai.retriever.search') as mocked:
                prompt = services._augment_with_knowledge(
                    'ASOSIY PROMPT', [{'role': 'assistant', 'content': 'salom'}], lang='uz',
                )
        mocked.assert_not_called()
        self.assertEqual(prompt, 'ASOSIY PROMPT')


class AIChatKnowledgeViewTests(TestCase):
    """Chat endpointi — til va bilim bazasi (augment) bilan ishlashi."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()

    @override_settings(AI_ENABLED=True, AI_MODEL='test-model')
    @patch('apps.ai.views.services.chat', return_value='Ответ')
    def test_lang_and_augment_passed_to_service(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL,
            {'messages': [{'role': 'user', 'content': 'квартира'}], 'lang': 'ru'},
            format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        kwargs = mocked_chat.call_args.kwargs
        self.assertEqual(kwargs.get('lang'), 'ru')
        self.assertTrue(kwargs.get('augment'))

    @override_settings(AI_ENABLED=True, AI_MODEL='test-model')
    @patch('apps.ai.views.services.chat', return_value='Javob')
    def test_unknown_lang_becomes_none(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL,
            {'messages': [{'role': 'user', 'content': 'salom'}], 'lang': 'de'},
            format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertIsNone(mocked_chat.call_args.kwargs.get('lang'))


class SystemPromptLangTests(TestCase):
    """Tilga mos system prompt tanlanishi."""

    def test_get_user_system_prompt_by_lang(self):
        self.assertEqual(services.get_user_system_prompt('ru'), services.USER_SYSTEM_PROMPT_RU)
        self.assertEqual(services.get_user_system_prompt('en'), services.USER_SYSTEM_PROMPT_EN)
        self.assertEqual(services.get_user_system_prompt('uz'), services.USER_SYSTEM_PROMPT)
        # Noma'lum yoki bo'sh til — o'zbekcha (asosiy) prompt.
        self.assertEqual(services.get_user_system_prompt('fr'), services.USER_SYSTEM_PROMPT)
        self.assertEqual(services.get_user_system_prompt(None), services.USER_SYSTEM_PROMPT)
