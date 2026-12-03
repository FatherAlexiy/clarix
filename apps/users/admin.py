from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    ordering = ('-date_joined',)
    list_display = ('email', 'username', 'email_verified', 'is_active', 'is_staff', 'date_joined')
    list_filter = ('is_active', 'is_staff', 'email_verified')
    search_fields = ('email', 'username')
    fieldsets = UserAdmin.fieldsets + (
        ('Clarix', {'fields': ('email_verified', 'token_version', 'ui_preferences')}),
    )
    readonly_fields = ('token_version',)
