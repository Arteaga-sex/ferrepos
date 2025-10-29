# ferrepos/urls.py
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from pos import views as pos_views

urlpatterns = [
    # --- URLs Principales ---
    path('admin/', admin.site.urls),
    path('', pos_views.home_dispatch_view, name='home'),

    # --- URLs de la App POS ---
    path('pos/', include('pos.urls')),

    # --- URLs de Autenticación (Explícitas) ---

    # 1. URL de Login: Apunta a nuestra plantilla correcta.
    path(
        'accounts/login/',
        auth_views.LoginView.as_view(template_name='pos/login.html'),
        name='login'
    ),

    # 2. URL de Logout: Usa la vista de Logout por defecto.
    path(
        'accounts/logout/',
        auth_views.LogoutView.as_view(),
        name='logout'
    ),
]