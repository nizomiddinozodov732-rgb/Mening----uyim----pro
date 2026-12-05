from django.contrib import admin

from .models import (
    LimitNotification, LimitPlan, LimitRule, Payment, PaymentSettings,
    QuotaLog, SmsInbox, UserLimit,
)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'amount', 'payable_amount', 'method', 'status',
        'plan', 'created_at',
    )
    list_filter = ('method', 'status', 'plan')
    search_fields = ('order_id', 'payme_transaction_id', 'user__username')
    readonly_fields = ('created_at',)


@admin.register(PaymentSettings)
class PaymentSettingsAdmin(admin.ModelAdmin):
    list_display = ('card_enabled', 'card_number', 'card_holder', 'sms_auto_confirm')


@admin.register(SmsInbox)
class SmsInboxAdmin(admin.ModelAdmin):
    list_display = ('id', 'parsed_amount', 'is_matched', 'matched_payment', 'created_at')
    list_filter = ('is_matched',)
    readonly_fields = ('created_at',)


@admin.register(LimitPlan)
class LimitPlanAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'name', 'group', 'plan_type', 'quantity', 'duration_days',
        'price', 'is_default', 'is_active', 'sort_order',
    )
    list_filter = ('group', 'plan_type', 'is_default', 'is_active')
    search_fields = ('name',)


@admin.register(LimitRule)
class LimitRuleAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'name', 'group', 'rule_type', 'kind', 'threshold_percent',
        'quantity', 'period_days', 'auto_renew', 'severity', 'priority',
        'is_active',
    )
    list_filter = ('rule_type', 'group', 'kind', 'severity', 'is_active')
    search_fields = ('name',)


@admin.register(UserLimit)
class UserLimitAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'name', 'plan_type', 'quantity', 'used', 'is_active',
        'source', 'auto_renew', 'period_days', 'expires_at', 'created_at',
    )
    list_filter = ('is_active', 'plan_type', 'source', 'auto_renew')
    search_fields = ('user__username', 'name')
    readonly_fields = ('created_at', 'renewed_count', 'last_renewed_at')


@admin.register(QuotaLog)
class QuotaLogAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'kind', 'action', 'used', 'limit', 'remaining',
        'created_at',
    )
    list_filter = ('kind', 'action')
    search_fields = ('user__username', 'detail')
    readonly_fields = ('created_at',)


@admin.register(LimitNotification)
class LimitNotificationAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'user', 'kind', 'severity', 'percent', 'title', 'is_read',
        'created_at',
    )
    list_filter = ('kind', 'severity', 'is_read')
    search_fields = ('user__username', 'title', 'message')
    readonly_fields = ('created_at',)
