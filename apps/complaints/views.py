from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from .models import Complaint
from .serializers import ComplaintSerializer

class ComplaintViewSet(viewsets.ModelViewSet):
    queryset = Complaint.objects.all()
    serializer_class = ComplaintSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve', 'update', 'partial_update', 'destroy']:
            # Admin only or owner only
            return [permissions.IsAuthenticated()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_admin or user.is_super_admin:
            return Complaint.objects.all()
        return Complaint.objects.filter(complainant=user)

    def perform_create(self, serializer):
        # Holat va admin javobi faqat adminlar tomonidan (dashboard orqali)
        # belgilanadi — foydalanuvchi ularni to'g'ridan-to'g'ri kirita olmaydi.
        complaint = serializer.save(
            complainant=self.request.user, status='pending', admin_response='',
        )
        if not complaint.accused:
            if complaint.property and complaint.property.owner:
                complaint.accused = complaint.property.owner
            elif complaint.material and complaint.material.store and complaint.material.store.owner:
                complaint.accused = complaint.material.store.owner
            elif complaint.store and complaint.store.owner:
                complaint.accused = complaint.store.owner
            if complaint.accused:
                complaint.save(update_fields=['accused'])

    def perform_update(self, serializer):
        user = self.request.user
        # Holat, admin javobi, ayblanuvchi va muallif faqat adminlar tomonidan
        # o'zgartiriladi; oddiy foydalanuvchi faqat o'z shikoyati mazmunini
        # (mavzu/izoh) tahrirlay oladi.
        if not (user.is_admin or user.is_super_admin):
            instance = serializer.instance
            serializer.save(
                status=instance.status,
                admin_response=instance.admin_response,
                accused=instance.accused,
                complainant=instance.complainant,
            )
        else:
            serializer.save()
