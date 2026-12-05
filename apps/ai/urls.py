from django.urls import path

from .views import AdminAIChatView, AIChatView

app_name = 'ai'

urlpatterns = [
    path('chat/', AIChatView.as_view(), name='chat'),
    path('admin-chat/', AdminAIChatView.as_view(), name='admin-chat'),
]
