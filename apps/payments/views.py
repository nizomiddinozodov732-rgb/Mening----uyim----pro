import hashlib
import hmac
import json
import logging
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import payme, sms
from .models import (
    Payment, PaymentMethod, PaymentSettings, SmsInbox, SUBSCRIPTION_PLANS,
    generate_payable_amount,
)
from .serializers import PaymentSerializer

logger = logging.getLogger(__name__)


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    """Faqat o'qish uchun: to'lovlar `subscribe`/`demo_pay` action'lari yoki
    admin panel orqali yaratiladi. To'g'ridan-to'g'ri POST/PUT orqali summani
    yoki usulni soxtalashtirishning oldini olamiz.
    """
    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]
    # `@action(throttle_scope=...)` ishlashi uchun sinf darajasida e'lon qilinadi;
    # bo'sh qiymat — bu action'lar odatdagi throttle bilan ishlaydi.
    throttle_scope = None

    def get_queryset(self):
        if self.request.user.is_admin or self.request.user.is_super_admin:
            return Payment.objects.all()
        return Payment.objects.filter(user=self.request.user)

    @action(detail=False, methods=['post'])
    def demo_pay(self, request):
        """Simulates Payme/Click/Uzum/Card checkout process in sandbox"""
        # Faqat dev rejimida ishlaydi — productionda soxta to'lovni bloklaymiz.
        if not settings.DEBUG:
            return Response(
                {'error': 'Bu endpoint faqat dev rejimida ishlaydi'},
                status=404,
            )

        amount = request.data.get('amount')
        method = request.data.get('method')
        property_id = request.data.get('property_id')

        if not amount or not method:
            return Response({'error': 'Narx va to\'lov turi kiritilishi shart!'}, status=400)

        try:
            amount = Decimal(str(amount))
        except (InvalidOperation, TypeError, ValueError):
            return Response({'error': 'To\'lov summasi noto\'g\'ri.'}, status=400)

        if amount <= 0:
            return Response({'error': 'To\'lov summasi noldan katta bo\'lishi kerak.'}, status=400)

        # Create pending payment
        payment = Payment.objects.create(
            user=request.user,
            property_id=property_id,
            amount=amount,
            method=method,
            status='pending',
            transaction_id=str(uuid.uuid4())
        )

        # Simulate provider response - 95% success rate
        import random
        success = random.random() < 0.95

        if success:
            payment.status = 'completed'
            payment.save()
            return Response({
                'status': 'success',
                'message': 'To\'lov muvaffaqiyatli amalga oshirildi!',
                'payment': PaymentSerializer(payment, context={'request': request}).data
            })
        else:
            payment.status = 'failed'
            payment.save()
            return Response({
                'status': 'failed',
                'message': 'To\'lov jarayonida xatolik yuz berdi!',
                'payment': PaymentSerializer(payment, context={'request': request}).data
            }, status=400)

    @action(detail=False, methods=['post'], throttle_scope='payment_create')
    def subscribe(self, request):
        """Obuna uchun to'lov yaratadi va Payme to'lov havolasini qaytaradi.

        To'lov faqat Payme tomonidan tasdiqlangach (`PerformTransaction`)
        faollashadi — bu yerda obuna **berilmaydi**.
        """
        plan = request.data.get('plan')
        method = request.data.get('method', 'payme')

        if plan not in SUBSCRIPTION_PLANS:
            return Response({'error': 'Noto\'g\'ri obuna rejasi.'}, status=400)

        if method == 'card':
            return self._create_card_payment(request, plan)

        if method != 'payme':
            return Response(
                {'error': 'Bu to\'lov usuli hozircha mavjud emas.'},
                status=400,
            )

        payment = Payment.objects.create(
            user=request.user,
            amount=SUBSCRIPTION_PLANS[plan]['price'],
            method='payme',
            status='pending',
            plan=plan,
            order_id=uuid.uuid4().hex,
        )

        return Response({
            'status': 'pending',
            'order_id': payment.order_id,
            'payment_id': payment.id,
            'plan': plan,
            'amount': str(payment.amount),
            'method': 'payme',
            'pay_link': payme.build_pay_link(payment),
        })

    def _create_card_payment(self, request, plan):
        """Kartaga o'tkazma uchun to'lov yaratadi (SMS orqali tasdiqlanadi)."""
        settings_obj = PaymentSettings.get_settings()
        if not settings_obj.card_enabled or not settings_obj.card_number:
            return Response(
                {'error': "Kartaga o'tkazma hozircha mavjud emas."},
                status=400,
            )

        base = SUBSCRIPTION_PLANS[plan]['price']
        order_id = uuid.uuid4().hex
        payment = Payment.objects.create(
            user=request.user,
            amount=base,
            method='card',
            status='pending',
            plan=plan,
            order_id=order_id,
            transaction_id=order_id,
            payable_amount=generate_payable_amount(base),
        )

        return Response({
            'status': 'pending',
            'order_id': payment.order_id,
            'payment_id': payment.id,
            'plan': plan,
            'amount': str(payment.amount),
            'payable_amount': str(payment.payable_amount),
            'method': 'card',
            'card': {
                'number': settings_obj.card_number,
                'holder': settings_obj.card_holder,
                'bank': settings_obj.card_bank,
            },
        })

    @action(
        detail=False, methods=['get'], url_path='card-info',
        permission_classes=[permissions.AllowAny], authentication_classes=[],
    )
    def card_info(self, request):
        """Kartaga o'tkazma ma'lumotlari (karta raqami, egasi, rejalar)."""
        settings_obj = PaymentSettings.get_settings()
        return Response({
            'enabled': bool(settings_obj.card_enabled and settings_obj.card_number),
            'card_number': settings_obj.card_number,
            'card_holder': settings_obj.card_holder,
            'card_bank': settings_obj.card_bank,
            'plans': {
                key: {'price': str(value['price']), 'days': value['days']}
                for key, value in SUBSCRIPTION_PLANS.items()
            },
        })

    @action(detail=False, methods=['get'], url_path=r'status/(?P<order_id>[^/.]+)')
    def payment_status(self, request, order_id=None):
        """To'lov holatini qaytaradi (frontend to'lovdan keyin so'rab turadi)."""
        payment = get_object_or_404(Payment, order_id=order_id)
        if payment.user_id != request.user.id and not (
            request.user.is_admin or request.user.is_super_admin
        ):
            raise PermissionDenied("Bu to'lovga ruxsatingiz yo'q.")

        from .quota import get_quota_status

        return Response({
            'order_id': payment.order_id,
            'status': payment.status,
            'plan': payment.plan,
            'kind': payment.kind,
            'credits': payment.credits,
            'amount': str(payment.amount),
            # Obuna holati to'lov egasiga tegishli (admin boshqaning to'lovini
            # so'raganda noto'g'ri ma'lumot chiqmasligi uchun).
            'is_subscribed': payment.user.is_subscribed,
            'subscription_end': payment.user.subscription_end,
            'limit': get_quota_status(payment.user),
        })

    @action(
        detail=False, methods=['get'], url_path='listing-config',
        permission_classes=[permissions.AllowAny],
    )
    def listing_config(self, request):
        """E'lon joylashtirish to'lovi sozlamalari.

        E'lon joylashtirish to'lovi butunlay o'chirilgan — hamma uchun bepul,
        shuning uchun `listing_payment_enabled` har doim `False` qaytadi.
        """
        settings_obj = PaymentSettings.get_settings()

        return Response({
            'listing_payment_enabled': False,
            'listing_fee': str(settings_obj.listing_fee),
            'card_enabled': bool(settings_obj.card_enabled and settings_obj.card_number),
            'card_number': settings_obj.card_number,
            'card_holder': settings_obj.card_holder,
            'card_bank': settings_obj.card_bank,
            'user_has_paid': True,
        })

    @action(detail=False, methods=['post'], url_path='pay-listing', throttle_scope='payment_create')
    def pay_listing(self, request):
        """E'lon joylashtirish to'lovi butunlay o'chirilgan — hamma uchun bepul.

        To'lov talab qilinmagani uchun bu endpoint har doim xato (bepul)
        javobini qaytaradi.
        """
        return Response(
            {'error': "E'lon joylashtirish bepul, to'lov talab qilinmaydi."},
            status=400,
        )

    @action(
        detail=False, methods=['get'], url_path='methods',
        permission_classes=[permissions.AllowAny], authentication_classes=[],
    )
    def methods(self, request):
        """Faol to'lov usullari ro'yxati (admin panelda boshqariladi)."""
        qs = PaymentMethod.objects.filter(is_active=True)
        return Response([
            {
                'code': m.code,
                'name': m.name,
                'instructions': m.instructions,
                'sort_order': m.sort_order,
            }
            for m in qs
        ])

    @action(detail=False, methods=['get'], url_path='quota')
    def quota(self, request):
        """Foydalanuvchining joriy e'lon/mahsulot limit holati.

        Frontend bu ma'lumot orqali limitga yaqinlashganda ogohlantiradi va
        limit tugaganda to'lov sahifasiga yo'naltiradi. Ixtiyoriy `kind`
        parametri berilsa — faqat shu tur uchun holat qaytariladi.
        """
        from .quota import InvalidQuotaKind, get_quota_status, get_slot_status

        kind = request.query_params.get('kind')
        if kind:
            try:
                return Response(get_slot_status(request.user, kind))
            except InvalidQuotaKind as exc:
                return Response(
                    {'error': str(exc), 'code': 'invalid_quota_kind'}, status=400,
                )
        return Response(get_quota_status(request.user))

    @action(detail=False, methods=['get'], url_path='quota/live')
    def quota_live(self, request):
        """Real vaqtli yengil limit holati (frontend polling uchun).

        To'liq holatga qaraganda yengil javob qaytaradi — foydalanuvchi
        interfeysi bu endpointni muntazam so'rab, limit holatini, ogohlantirish
        darajasini va o'qilmagan xabarlar sonini yangilab turadi.
        """
        from .quota import get_quota_live
        return Response(get_quota_live(request.user))

    @action(detail=False, methods=['get'], url_path='quota/history')
    def quota_history(self, request):
        """Foydalanuvchining limit hodisalari jurnali (filtr va sahifalash).

        Query parametrlari:

        - `kind` — `listing`/`material` (sinonimlar qabul qilinadi).
        - `action` — `allowed`/`credit_used`/`blocked`/`credits_added`.
        - `limit` (1..100), `offset` — sahifalash (eng yangisidan).

        Noto'g'ri filtr berilganda 400 va aniq xatolik xabari qaytariladi.
        """
        from .quota import InvalidQuotaKind, get_quota_history

        try:
            data = get_quota_history(
                request.user,
                kind=request.query_params.get('kind'),
                action=request.query_params.get('action'),
                limit=request.query_params.get('limit', 20),
                offset=request.query_params.get('offset', 0),
            )
        except InvalidQuotaKind as exc:
            return Response(
                {'error': str(exc), 'code': 'invalid_quota_filter'}, status=400,
            )
        return Response(data)

    @action(detail=False, methods=['get'], url_path='quota/stats')
    def quota_stats(self, request):
        """Limit hodisalari bo'yicha jamlanma statistika (bitta so'rovda)."""
        from .quota import get_quota_stats
        return Response(get_quota_stats(request.user))

    @action(detail=False, methods=['get'], url_path='limit-plans')
    def limit_plans(self, request):
        """Foydalanuvchi guruhiga mos faol limit paketlari ro'yxati."""
        from .models import LimitPlan
        from .quota import _serialize_plan

        return Response([_serialize_plan(p) for p in LimitPlan.plans_for(request.user)])

    @action(detail=False, methods=['post'], url_path='buy-plan', throttle_scope='payment_create')
    def buy_plan(self, request):
        """Limit paketini sotib olish uchun to'lov yaratadi.

        To'lov tasdiqlangach (`approve` yoki Payme `PerformTransaction`) paket
        foydalanuvchiga faol limit sifatida beriladi.
        """
        from .models import LimitPlan
        from .quota import get_quota_status

        try:
            plan_id = int(request.data.get('plan_id'))
        except (TypeError, ValueError):
            return Response({'error': "Limit paketi tanlanmagan."}, status=400)

        plan = LimitPlan.objects.filter(pk=plan_id, is_active=True).first()
        if plan is None:
            return Response({'error': "Limit paketi topilmadi."}, status=400)

        group = getattr(request.user, 'profession', None) or 'customer'
        if plan.group != group:
            return Response(
                {'error': "Bu paket sizning guruhingizga mo'ljallanmagan."},
                status=400,
            )

        amount = plan.price
        method = request.data.get('method', 'payme')
        base = {
            'plan_id': plan.id,
            'plan_name': plan.name,
            'plan_type': plan.plan_type,
            'quantity': plan.quantity,
            'duration_days': plan.duration_days,
            'duration_label': plan.duration_label,
            'amount': str(amount),
        }

        if method == 'card':
            settings_obj = PaymentSettings.get_settings()
            if not settings_obj.card_enabled or not settings_obj.card_number:
                return Response(
                    {'error': "Kartaga o'tkazma hozircha mavjud emas."}, status=400,
                )
            order_id = uuid.uuid4().hex
            payment = Payment.objects.create(
                user=request.user, amount=amount, method='card', status='pending',
                kind='limit', limit_plan=plan, order_id=order_id,
                transaction_id=order_id,
                payable_amount=generate_payable_amount(amount),
            )
            return Response({
                'status': 'pending', 'order_id': payment.order_id,
                'payment_id': payment.id, 'method': 'card',
                'payable_amount': str(payment.payable_amount),
                'card': {
                    'number': settings_obj.card_number,
                    'holder': settings_obj.card_holder,
                    'bank': settings_obj.card_bank,
                },
                'quota': get_quota_status(request.user),
                **base,
            })

        if method == 'payme':
            payment = Payment.objects.create(
                user=request.user, amount=amount, method='payme', status='pending',
                kind='limit', limit_plan=plan, order_id=uuid.uuid4().hex,
            )
            return Response({
                'status': 'pending', 'order_id': payment.order_id,
                'payment_id': payment.id, 'method': 'payme',
                'pay_link': payme.build_pay_link(payment),
                'quota': get_quota_status(request.user),
                **base,
            })

        # Admin qo'shgan boshqa usullar — qo'lda (admin) tasdiqlanadi.
        method_obj = PaymentMethod.objects.filter(code=method, is_active=True).first()
        if method_obj is None:
            return Response({'error': "Bu to'lov usuli hozircha mavjud emas."}, status=400)
        payment = Payment.objects.create(
            user=request.user, amount=amount, method=method, status='pending',
            kind='limit', limit_plan=plan, order_id=uuid.uuid4().hex,
        )
        return Response({
            'status': 'pending', 'order_id': payment.order_id,
            'payment_id': payment.id, 'method': method, 'manual': True,
            'instructions': method_obj.instructions,
            'quota': get_quota_status(request.user),
            **base,
        })

    @action(detail=False, methods=['get'], url_path='limit-notifications')
    def limit_notifications(self, request):
        """Foydalanuvchining limit holati haqidagi xabarlari (eng yangisidan).

        Ixtiyoriy `severity` filtri (`info`/`warning`/`critical`) va
        `unread=1` (faqat o'qilmaganlar) qo'llab-quvvatlanadi.
        """
        from .models import LimitNotification

        qs = LimitNotification.objects.filter(user=request.user)
        severity = request.query_params.get('severity')
        if severity in ('info', 'warning', 'critical'):
            qs = qs.filter(severity=severity)
        if request.query_params.get('unread') in ('1', 'true', 'True'):
            qs = qs.filter(is_read=False)
        try:
            limit = max(1, min(int(request.query_params.get('limit', 20)), 100))
            offset = max(0, int(request.query_params.get('offset', 0)))
        except (TypeError, ValueError):
            limit, offset = 20, 0

        return Response({
            'count': qs.count(),
            'unread': LimitNotification.objects.filter(
                user=request.user, is_read=False).count(),
            'results': [
                {
                    'id': n.id,
                    'kind': n.kind,
                    'kind_display': n.get_kind_display(),
                    'severity': n.severity,
                    'severity_display': n.get_severity_display(),
                    'percent': n.percent,
                    'title': n.title,
                    'message': n.message,
                    'is_read': n.is_read,
                    'created_at': n.created_at,
                }
                for n in qs[offset:offset + limit]
            ],
        })

    @action(detail=False, methods=['post'], url_path='limit-notifications/read')
    def limit_notifications_read(self, request):
        """Xabarlarni o'qilgan deb belgilaydi (barchasini yoki `ids` bo'yicha)."""
        from .models import LimitNotification

        qs = LimitNotification.objects.filter(user=request.user, is_read=False)
        ids = request.data.get('ids')
        if ids:
            try:
                qs = qs.filter(id__in=[int(i) for i in ids])
            except (TypeError, ValueError):
                return Response({'error': "Noto'g'ri id ro'yxati."}, status=400)
        return Response({'updated': qs.update(is_read=True)})


@method_decorator(csrf_exempt, name='dispatch')
class PaymeMerchantView(APIView):
    """Payme (Paycom) Merchant API callback manzili.

    Payme serverlari shu endpointga JSON-RPC 2.0 so'rovlarini yuboradi.
    Autentifikatsiya HTTP Basic orqali (`Paycom` + merchant kaliti).
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'payme'

    def post(self, request):
        if not payme.check_auth(request):
            return JsonResponse(
                payme._error(None, payme.ERR_AUTH, 'Insufficient privileges'),
                status=200,
            )

        try:
            body = json.loads(request.body.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            return JsonResponse(
                payme._error(None, -32700, 'Parse error'),
                status=200,
            )

        rpc_id = body.get('id')
        method = body.get('method') or ''
        params = body.get('params') or {}
        if not isinstance(params, dict):
            return JsonResponse(
                payme._error(rpc_id, payme.ERR_INVALID_REQUEST, "Noto'g'ri so'rov"),
                status=200,
            )

        payload = payme.PaymeMerchantService().dispatch(method, params, rpc_id)
        return JsonResponse(payload, status=200)


@method_decorator(csrf_exempt, name='dispatch')
class SmsWebhookView(APIView):
    """Bank SMS'ini qabul qilib, to'lovni avtomatik tasdiqlaydi.

    Telefondagi SMS forwarder ilova shu manzilga SMS matnini yuboradi:
    `POST /api/v1/payments/sms-webhook/` + `X-SMS-Token: <token>` sarlavhasi.
    Token super admin panelidan olinadi.
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'sms_webhook'

    def post(self, request):
        settings_obj = PaymentSettings.get_settings()
        # Tokenni faqat sarlavha orqali qabul qilamiz — query parametr
        # tokenlar loglarga tushib qolishi mumkin, shu sabab qo'llanmaydi.
        token = request.headers.get('X-SMS-Token') or ''
        if not settings_obj.sms_token or not hmac.compare_digest(token, settings_obj.sms_token):
            return JsonResponse({'error': 'Invalid token'}, status=403)

        text = ''
        if 'application/json' in (request.content_type or ''):
            try:
                body = json.loads(request.body.decode('utf-8') or '{}')
                text = (body or {}).get('text') or ''
            except (ValueError, UnicodeDecodeError):
                text = ''
        else:
            text = request.body.decode('utf-8', 'ignore')

        if not text.strip():
            return JsonResponse({'error': "SMS matni bo'sh"}, status=400)

        # Replay himoyasi: bir xil SMS matni qisqa muddat ichida takror yuborilsa,
        # qayta ishlanmaydi. `cache.add` atomik — True qaytarsa birinchi marta.
        text_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
        if not cache.add(f'sms-dedup:{text_hash}', True, timeout=600):
            return JsonResponse({'status': 'duplicate'})

        if not settings_obj.sms_auto_confirm:
            # Avtomatik tasdiq o'chirilgan — SMS faqat jurnalga yoziladi.
            entry = SmsInbox.objects.create(
                raw_text=text, parsed_amount=sms.extract_amount(text),
            )
        else:
            entry = sms.register_sms(text)

        return JsonResponse({
            'status': 'matched' if entry.is_matched else 'unmatched',
            'payment_id': entry.matched_payment_id,
            'parsed_amount': str(entry.parsed_amount) if entry.parsed_amount is not None else None,
        })
