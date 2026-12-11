from django.urls import path
from .views import (
    DashboardStatsView, ServerStatusView, TopUsersView,
    AdminUsersListView, AdminPropertiesView, AdminComplaintsView,
    HomeStatsView,
    # To'lovlar va limit tizimi boshqaruvi (super admin).
    AdminPaymentsView, AdminPaymentSettingsView, AdminPaymentActionView,
    AdminPaymentReportView, AdminPaymentMethodListView,
    AdminPaymentMethodDetailView, AdminLimitPlanView, AdminQuotaLogView,
    AdminUserLimitView, AdminUserLimitDetailView, AdminQuotaOverviewView,
    AdminLimitRuleView, AdminQuotaReportView,
)
from .views_extra import (
    CommandCenterView, AIMonitoringView, AIMonitoringAnalyzeView, RegionStatsView,
    BusinessAnalyticsView, VerifiedCenterView,
    MarketingCenterView, MassNotificationView, AuditLogView,
    ConstructionProjectsView, SecurityCenterView, BlockIPView,
    AdminPasswordChangeView, SiteSettingView, NewsView, OnlineUsersView,
    PriceHistoryView, AIApiConfigView, AICreditCheckView, CalculatorTextsView,
    AITestView, RevenueCenterView,
)

urlpatterns = [
    path('stats/', DashboardStatsView.as_view(), name='dashboard_stats'),
    path('home-stats/', HomeStatsView.as_view(), name='home_stats'),
    path('server-status/', ServerStatusView.as_view(), name='server_status'),
    path('top-users/', TopUsersView.as_view(), name='top_users'),
    path('users/', AdminUsersListView.as_view(), name='admin_users'),
    path('properties/', AdminPropertiesView.as_view(), name='admin_properties'),
    path('complaints/', AdminComplaintsView.as_view(), name='admin_complaints'),
    # To'lovlar boshqaruvi (super admin).
    path('payments/', AdminPaymentsView.as_view(), name='admin_payments'),
    path('payments/settings/', AdminPaymentSettingsView.as_view(), name='admin_payment_settings'),
    path('payments/report/', AdminPaymentReportView.as_view(), name='admin_payment_report'),
    path('payments/<int:pk>/action/', AdminPaymentActionView.as_view(), name='admin_payment_action'),
    # To'lov usullari.
    path('payment-methods/', AdminPaymentMethodListView.as_view(), name='admin_payment_methods'),
    path('payment-methods/<int:pk>/', AdminPaymentMethodDetailView.as_view(), name='admin_payment_method_detail'),
    # Limit paketlari (ro'yxat/yaratish va tahrir/o'chirish).
    path('limits/', AdminLimitPlanView.as_view(), name='admin_limit_plans'),
    path('limits/<int:pk>/', AdminLimitPlanView.as_view(), name='admin_limit_plan_detail'),
    # Foydalanuvchi limitlari (qo'lda berish/bekor qilish).
    path('user-limits/', AdminUserLimitView.as_view(), name='admin_user_limits'),
    path('user-limits/<int:pk>/', AdminUserLimitDetailView.as_view(), name='admin_user_limit_detail'),
    # Limit hodisalari jurnali va real vaqt kuzatuvi.
    path('quota-logs/', AdminQuotaLogView.as_view(), name='admin_quota_logs'),
    path('quota/overview/', AdminQuotaOverviewView.as_view(), name='admin_quota_overview'),
    path('quota/report/', AdminQuotaReportView.as_view(), name='admin_quota_report'),
    # Limit qoidalari (dinamik, stsenariy asosidagi boshqaruv).
    path('limit-rules/', AdminLimitRuleView.as_view(), name='admin_limit_rules'),
    path('limit-rules/<int:pk>/', AdminLimitRuleView.as_view(), name='admin_limit_rule_detail'),
    # New Super Admin endpoints
    path('command-center/', CommandCenterView.as_view(), name='command_center'),
    path('ai-monitoring/', AIMonitoringView.as_view(), name='ai_monitoring'),
    path('ai-analyze/', AIMonitoringAnalyzeView.as_view(), name='ai_analyze'),
    path('region-stats/', RegionStatsView.as_view(), name='region_stats'),
    path('business-analytics/', BusinessAnalyticsView.as_view(), name='business_analytics'),
    path('revenue-center/', RevenueCenterView.as_view(), name='revenue_center'),
    path('verified-center/', VerifiedCenterView.as_view(), name='verified_center'),
    path('marketing/', MarketingCenterView.as_view(), name='marketing'),
    path('notifications/', MassNotificationView.as_view(), name='notifications'),
    path('audit-logs/', AuditLogView.as_view(), name='audit_logs'),
    path('projects/', ConstructionProjectsView.as_view(), name='projects'),
    path('security/', SecurityCenterView.as_view(), name='security'),
    path('security/block-ip/', BlockIPView.as_view(), name='block_ip'),
    path('change-password/', AdminPasswordChangeView.as_view(), name='change_password'),
    path('settings/', SiteSettingView.as_view(), name='site_settings'),
    path('prices/history/', PriceHistoryView.as_view(), name='price_history'),
    path('news/', NewsView.as_view(), name='news'),
    path('online-users/', OnlineUsersView.as_view(), name='online_users'),
    path('ai-config/', AIApiConfigView.as_view(), name='ai_config'),
    path('ai-test/', AITestView.as_view(), name='ai_test'),
    path('ai-credits/', AICreditCheckView.as_view(), name='ai_credits'),
    path('calculator-texts/', CalculatorTextsView.as_view(), name='calculator_texts'),
]
