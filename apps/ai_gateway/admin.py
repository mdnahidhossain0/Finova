from django import forms
from django.contrib import admin
from django.core.exceptions import ImproperlyConfigured

from .models import AIProviderConfig
from .services import _active_key, encrypt_credential, validate_base_url


class AIProviderConfigForm(forms.ModelForm):
    base_url = forms.URLField(required=False, assume_scheme="https")
    credential = forms.CharField(label="API key", widget=forms.PasswordInput(render_value=False), required=False)

    class Meta:
        model = AIProviderConfig
        fields = ("name", "provider", "model_name", "base_url", "credential", "enabled")

    def clean(self):
        data = super().clean()
        data["base_url"] = validate_base_url(data.get("provider"), data.get("base_url", ""))
        if not self.instance.pk and not data.get("credential"):
            self.add_error("credential", "API key is required.")
        if self.instance.pk and data.get("name") != self.instance.name and not data.get("credential"):
            self.add_error("credential", "Re-enter the API key when renaming this provider.")
        if data.get("credential"):
            try:
                _active_key()
            except ImproperlyConfigured:
                self.add_error(None, "Configure a valid provider encryption key before saving API credentials.")
        return data


@admin.register(AIProviderConfig)
class AIProviderConfigAdmin(admin.ModelAdmin):
    form = AIProviderConfigForm
    list_display = ("name", "provider", "model_name", "enabled", "updated_at")
    readonly_fields = ("created_by",)

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        credential = form.cleaned_data.get("credential")
        if credential:
            obj.key_version, obj.credential_nonce, obj.credential_ciphertext = encrypt_credential(obj.name, credential)
        obj.created_by = request.user
        super().save_model(request, obj, form, change)

