from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'', views.PaymentViewSet)

urlpatterns = [
    # Payme (Paycom) Merchant API callback manzili — router'dan oldin turishi shart,
    # aks holda `<pk>` namunasi `payme`ni ushlab qoladi.
    path('payme/', views.PaymeMerchantView.as_view(), name='payme-merchant'),
    # Bank SMS forwarder ilovasi uchun webhook.
    path('sms-webhook/', views.SmsWebhookView.as_view(), name='sms-webhook'),
    path('', include(router.urls)),
]
