# pos/forms.py
from django import forms
from django.contrib.auth.models import User, Group
from django.contrib.auth.forms import UserCreationForm
from .models import Product


class ProductForm(forms.ModelForm):
    # ... (esta clase se queda igual) ...
    class Meta:
        model = Product
        fields = ['name', 'sku', 'price', 'cost', 'stock', 'reorder_level', 'category', 'supplier']
        # ... widgets, etc.


# --- FORMULARIO DE EMPLEADO SIMPLIFICADO ---
class EmployeeForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User

        # ¡LÍNEA MODIFICADA!
        # Ahora solo pedimos explícitamente el nombre de usuario.
        # Los campos de contraseña son añadidos automáticamente por UserCreationForm.
        fields = ('username',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # (Opcional) Añadimos clases de Bootstrap a los campos generados
        self.fields['username'].widget.attrs.update({'class': 'form-control'})
        self.fields['password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control'})
