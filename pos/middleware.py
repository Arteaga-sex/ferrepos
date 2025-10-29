# pos/middleware.py
from django.shortcuts import redirect
from .models import CashDrawerSession


class CashDrawerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Primero, dejamos que la petición llegue a su destino.
        response = self.get_response(request)

        # Obtenemos el nombre de la URL a la que se intentó acceder.
        # Si no se puede, no hacemos nada.
        try:
            url_name = request.resolver_match.url_name
        except AttributeError:
            return response

        # --- REGLA ÚNICA Y SIMPLE ---
        # Si el usuario es un VENDEDOR (no-staff)...
        if request.user.is_authenticated and not request.user.is_staff:

            # Y está tratando de acceder a una página que requiere caja...
            if url_name == 'pos_main':

                # ...y NO tiene una caja abierta...
                has_open_session = CashDrawerSession.objects.filter(
                    user=request.user, end_time__isnull=True
                ).exists()

                if not has_open_session:
                    # ...entonces lo redirigimos a abrir una.
                    return redirect('open_session')

        # Para todos los demás casos, devolvemos la respuesta original.
        return response