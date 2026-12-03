from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class ComplexityValidator:
    """Пароль должен содержать хотя бы одну букву и одну цифру."""

    def validate(self, password, user=None):
        if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
            raise ValidationError(
                _('Пароль должен содержать буквы и цифры.'),
                code='password_no_complexity',
            )

    def get_help_text(self):
        return _('Пароль должен содержать хотя бы одну букву и одну цифру.')
