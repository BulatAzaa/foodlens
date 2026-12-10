"""
Формы приложения accounts: регистрация, профиль, настройки питания.
"""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import ALLERGENS, UserPreferences


class RegisterForm(UserCreationForm):
    """Форма регистрации: имя пользователя, email, пароль и подтверждение."""

    email = forms.EmailField(
        label="Электронная почта", required=True, widget=forms.EmailInput(attrs={"class": "form-input"})
    )

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Добавляем единые CSS-классы к полям
        self.fields["username"].widget.attrs.update({"class": "form-input"})
        self.fields["password1"].widget.attrs.update({"class": "form-input"})
        self.fields["password2"].widget.attrs.update({"class": "form-input"})
        self.fields["username"].label = "Имя пользователя"
        self.fields["password1"].label = "Пароль"
        self.fields["password2"].label = "Подтверждение пароля"

    def clean_email(self):
        """Проверяет уникальность email."""
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Пользователь с такой электронной почтой уже зарегистрирован.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        if commit:
            user.save()
        return user


class ProfileForm(forms.ModelForm):
    """Форма редактирования имени и электронной почты."""

    class Meta:
        model = User
        fields = ("first_name", "email")
        labels = {"first_name": "Имя", "email": "Электронная почта"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].widget.attrs.update({"class": "form-input"})
        self.fields["email"].widget.attrs.update({"class": "form-input"})
        self.fields["email"].required = True


class PreferencesForm(forms.ModelForm):
    """Форма персональных настроек питания и анализа."""

    tracked_allergens = forms.MultipleChoiceField(
        label="Отслеживаемые аллергены",
        choices=ALLERGENS,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = UserPreferences
        fields = [
            "sugar_control",
            "max_sugar",
            "salt_control",
            "max_salt",
            "calories_control",
            "max_calories",
            "vegetarian",
            "vegan",
            "halal",
            "tracked_allergens",
            "daily_calorie_goal",
            "theme",
        ]
        widgets = {
            "max_sugar": forms.NumberInput(attrs={"class": "form-input", "step": "0.1", "min": "0"}),
            "max_salt": forms.NumberInput(attrs={"class": "form-input", "step": "0.1", "min": "0"}),
            "max_calories": forms.NumberInput(attrs={"class": "form-input", "step": "1", "min": "0"}),
            "daily_calorie_goal": forms.NumberInput(
                attrs={"class": "form-input", "step": "10", "min": "0"}
            ),
            "theme": forms.Select(attrs={"class": "form-input"}),
        }

    def clean(self):
        """Проверяет, что заданные пороги неотрицательны."""
        cleaned = super().clean()
        for field in ("max_sugar", "max_salt", "max_calories", "daily_calorie_goal"):
            value = cleaned.get(field)
            if value is not None and value < 0:
                self.add_error(field, "Значение не может быть отрицательным.")
        return cleaned
