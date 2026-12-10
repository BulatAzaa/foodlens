"""
Формы приложения diary.
"""

import math

from django import forms

from .models import DiaryEntry


def _valid_amount(value):
    """Проверяет, что количество — конечное положительное число."""
    if value is None:
        raise forms.ValidationError("Укажите количество продукта.")
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        raise forms.ValidationError("Некорректное количество продукта.")
    if value <= 0:
        raise forms.ValidationError("Количество должно быть больше нуля.")
    return value


class DiaryEntryForm(forms.ModelForm):
    """Форма добавления/редактирования записи дневника."""

    class Meta:
        model = DiaryEntry
        fields = ["amount", "unit", "eaten_at", "meal_type"]
        widgets = {
            "amount": forms.NumberInput(
                attrs={"class": "form-input", "step": "0.1", "min": "0.1"}
            ),
            "unit": forms.Select(attrs={"class": "form-input"}),
            "eaten_at": forms.DateTimeInput(
                attrs={"class": "form-input", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "meal_type": forms.Select(attrs={"class": "form-input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["eaten_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"]

    def clean_amount(self):
        return _valid_amount(self.cleaned_data.get("amount"))
