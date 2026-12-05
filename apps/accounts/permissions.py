"""Markazlashtirilgan avtorizatsiya permission klasslari.

S-AUTHZ-1: ilgari admin tekshiruvi view metodlari ichida (`if not
request.user.is_admin ...`) takrorlanar edi — bu mo'rt naqsh (yangi view'da
unutib ketish oson). Endi barcha admin endpoint'lari shu klasslardan
foydalanadi, tekshiruv esa `User.is_admin_user`/`is_super_admin_user`
property'lari orqali bir joyda aniqlanadi.
"""
from rest_framework.permissions import BasePermission


class IsAdmin(BasePermission):
    """Faqat admin yoki super admin (yoki Django staff/superuser)."""

    message = "Bu amal uchun admin huquqi talab qilinadi."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and user.is_authenticated and getattr(user, 'is_admin_user', False)
        )


class IsSuperAdmin(BasePermission):
    """Faqat super admin (yoki Django superuser)."""

    message = "Bu amal uchun super admin huquqi talab qilinadi."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and user.is_authenticated
            and getattr(user, 'is_super_admin_user', False)
        )
