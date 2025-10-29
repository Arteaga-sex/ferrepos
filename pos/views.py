# --- IMPORTS ---
import decimal
from datetime import datetime
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from django.http import HttpResponse
from django.db.models import Sum, Q, F
from django.utils import timezone
from django.db import transaction
from django.contrib.auth import logout
from django.contrib import messages
from django.contrib.auth.models import User, Group
from .models import Product, Sale, SaleItem, CashDrawerSession, Customer, SaleReturn, \
    SaleReturnItem, SystemConfiguration  # ¡AÑADIDO! Asumiendo que SystemConfiguration está aquí
from .reports import generate_excel_report, generate_pdf_report
from .forms import ProductForm, EmployeeForm  # ¡AÑADIDO! Importación de EmployeeForm

# --- CONSTANTES ---
CARD_PAYMENT_LIMIT = 1000.00


# --- FUNCIONES AUXILIARES ---
def is_in_group(user, group_name):
    """Verifica si el usuario pertenece a un grupo específico."""
    return user.groups.filter(name=group_name).exists()


def _render_cart(request):
    """Renderiza el contenido del carrito (HTMX partial)."""
    cart = request.session.get('cart', {})
    cart_items, cart_total = [], decimal.Decimal(0)
    if cart:
        products = Product.objects.filter(sku__in=cart.keys())
        product_map = {str(p.sku): p for p in products}
        for sku, data in cart.items():
            product = product_map.get(sku)
            if product:
                quantity = data['quantity']
                subtotal = decimal.Decimal(data['price']) * quantity
                cart_total += subtotal
                cart_items.append({'product': product, 'quantity': quantity, 'subtotal': subtotal})
    return render(request, 'pos/partials/cart_rows_all.html', {'cart_items': cart_items, 'cart_total': cart_total})


@transaction.atomic
def finalize_sale(request):
    """Procesa y guarda la venta, actualizando el inventario y limpiando la sesión."""
    cart = request.session.get('cart', {})
    if not cart:
        messages.error(request, "El carrito está vacío. No se puede finalizar la venta.")
        return redirect('pos_main')

    payment_method = request.session.get('payment_method', 'cash')
    customer_id = request.session.get('selected_customer_id')

    try:
        active_session = CashDrawerSession.objects.get(user=request.user, end_time__isnull=True)
    except CashDrawerSession.DoesNotExist:
        messages.error(request, "Debe abrir una sesión de caja antes de realizar ventas.")
        return redirect('open_session')

    customer = None
    if customer_id:
        try:
            customer = Customer.objects.get(id=customer_id)
        except Customer.DoesNotExist:
            pass

    total_amount = sum(decimal.Decimal(d['price']) * d['quantity'] for d in cart.values())

    sale = Sale.objects.create(
        user=request.user,
        total_amount=total_amount,
        cash_drawer_session=active_session,
        payment_method=payment_method,
        customer=customer
    )

    products_to_update, sale_items_to_create = [], []
    # Usamos select_for_update() para bloquear filas durante la transacción
    products_in_cart = Product.objects.select_for_update().filter(sku__in=cart.keys())

    for product in products_in_cart:
        sku_str = str(product.sku)
        quantity = cart[sku_str]['quantity']

        if product.stock < quantity:
            messages.error(request,
                           f"Stock insuficiente para {product.name}. Stock: {product.stock}, Solicitado: {quantity}.")
            raise Exception("Stock insufficient")  # Forzamos un rollback

        product.stock -= quantity
        products_to_update.append(product)
        sale_items_to_create.append(
            SaleItem(sale=sale, product=product, quantity=quantity, price=product.price)
        )

    Product.objects.bulk_update(products_to_update, ['stock'])
    SaleItem.objects.bulk_create(sale_items_to_create)

    # Limpiar la sesión
    del request.session['cart']
    if 'payment_method' in request.session: del request.session['payment_method']
    if 'selected_customer_id' in request.session: del request.session['selected_customer_id']

    return redirect('sale_success', sale_id=sale.id)


# --- VISTAS PRINCIPALES (DESPACHO Y ADMIN) ---
@login_required
def home_dispatch_view(request):
    """Redirige a dashboard (Admin) o POS (Vendedor)."""
    if is_in_group(request.user, 'Administradores'):
        return redirect('dashboard')
    elif is_in_group(request.user, 'Vendedores'):
        return redirect('pos_main')
    else:
        logout(request)
        return redirect('login')


@staff_member_required
def dashboard_view(request):
    """Vista principal para administradores (reportes y métricas)."""
    today = timezone.now().date()
    ventas_hoy = Sale.objects.filter(created_at__date=today).aggregate(total=Sum('total_amount'))['total'] or 0.00
    transacciones_hoy = Sale.objects.filter(created_at__date=today).count()
    ticket_promedio_hoy = ventas_hoy / transacciones_hoy if transacciones_hoy > 0 else 0.00
    sesiones_activas = CashDrawerSession.objects.filter(end_time__isnull=True).count()
    top_products = SaleItem.objects.values('product__name').annotate(total_sold=Sum('quantity')).order_by(
        '-total_sold')[:5]
    # Alertas de inventario bajo
    low_stock_products = Product.objects.filter(stock__lte=F('reorder_level'))
    context = {
        'ventas_hoy': ventas_hoy,
        'transacciones_hoy': transacciones_hoy,
        'ticket_promedio_hoy': ticket_promedio_hoy,
        'sesiones_activas': sesiones_activas,
        'top_products': top_products,
        'low_stock_products': low_stock_products
    }
    return render(request, 'pos/dashboard.html', context)


# --- VISTAS DE ADMINISTRADOR ---

@staff_member_required
def employee_list_view(request):
    """
    Muestra una lista de todos los empleados (usuarios no-superusuarios).
    """
    # Obtenemos todos los usuarios que no son superusuarios, para no mostrar al admin principal
    employees = User.objects.filter(is_superuser=False).order_by('username')

    context = {
        'employees': employees
    }
    return render(request, 'pos/employee_list.html', context)


@staff_member_required
def employee_create_view(request):
    """
    Maneja la creación de un nuevo empleado (vendedor).
    """
    if request.method == 'POST':
        form = EmployeeForm(request.POST)
        if form.is_valid():
            # Guarda el nuevo usuario
            new_employee = form.save()

            # Lo asignamos automáticamente al grupo 'Vendedores'
            try:
                vendedores_group = Group.objects.get(name='Vendedores')
                new_employee.groups.add(vendedores_group)
            except Group.DoesNotExist:
                # Opcional: Manejar el caso de que el grupo no exista
                messages.warning(request, "El grupo 'Vendedores' no existe. El usuario fue creado sin grupo.")

            messages.success(request, f"Vendedor '{new_employee.username}' creado con éxito.")
            return redirect('employee_list')
    else:
        form = EmployeeForm()

    return render(request, 'pos/employee_form.html', {'form': form})


@staff_member_required
def sales_report_view(request):
    """Vista de reportes de ventas con filtros y exportación."""
    sales = Sale.objects.all().order_by('-created_at')

    if request.method == 'POST':
        start_date_str = request.POST.get('start_date')
        end_date_str = request.POST.get('end_date')

        # Filtro de rango de fechas
        if start_date_str and end_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
                # Ajustamos la hora final al final del día
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').replace(hour=23, minute=59, second=59)
                sales = sales.filter(created_at__range=(start_date, end_date))
            except ValueError:
                messages.error(request, "Formato de fecha incorrecto.")

        # Exportación
        export_format = request.POST.get('export')
        if export_format == 'excel':
            return generate_excel_report(sales)
        elif export_format == 'pdf':
            return generate_pdf_report(sales)

    total_sales = sales.aggregate(total=Sum('total_amount'))['total'] or 0.00
    total_transactions = sales.count()
    average_ticket = total_sales / total_transactions if total_transactions > 0 else 0.00

    context = {
        'sales': sales,
        'total_sales': total_sales,
        'total_transactions': sales.count(),
        'average_ticket': average_ticket
    }
    return render(request, 'pos/sales_report.html', context)


# --- VISTAS DEL POS (VENDEDOR) ---
@login_required
def pos_view(request):
    """Vista principal del Punto de Venta."""
    # Limpiar cliente seleccionado al cargar la página del POS
    if 'selected_customer_id' in request.session:
        del request.session['selected_customer_id']

    # --- LÓGICA PARA OBTENER LA TASA DE CAMBIO ---
    try:
        # Busca el objeto de configuración para la tasa USD
        rate_obj = SystemConfiguration.objects.get(key='USD_TO_LOCAL_RATE')
        usd_rate = decimal.Decimal(rate_obj.value)
    except Exception:  # Captura si el modelo no existe, el objeto no existe, o si el valor es inválido
        # Provee un valor por defecto si falla la configuración, por ejemplo 36.5
        usd_rate = decimal.Decimal('36.5')
    # ---------------------------------------------

    context = {
        'usd_rate': usd_rate
    }

    return render(request, 'pos/pos_main.html', context)


@require_POST
@login_required
def add_product_view(request):
    """Agrega un producto al carrito por SKU o nombre (usado por HTMX)."""
    search_term = request.POST.get('sku', '').strip()
    if not search_term: return HttpResponse(status=400)
    try:
        # Búsqueda exacta por SKU o insensible a mayúsculas y minúsculas por nombre
        product = Product.objects.get(Q(sku__exact=search_term) | Q(name__iexact=search_term))
        cart = request.session.get('cart', {})
        sku_str = str(product.sku)
        current_quantity = cart.get(sku_str, {}).get('quantity', 0)

        if current_quantity + 1 > product.stock:
            return HttpResponse(status=204)  # No Content: Indica que no se pudo agregar por falta de stock

        if sku_str in cart:
            cart[sku_str]['quantity'] += 1
        else:
            cart[sku_str] = {'name': product.name, 'price': str(product.price), 'quantity': 1}

        request.session['cart'] = cart
        request.session.modified = True
        return _render_cart(request)

    except (Product.DoesNotExist, Product.MultipleObjectsReturned):
        return HttpResponse(status=404)


@require_POST
@login_required
def remove_from_cart_view(request, sku):
    """Elimina un producto del carrito (usado por HTMX)."""
    cart = request.session.get('cart', {})
    if str(sku) in cart:
        del cart[str(sku)]
        request.session['cart'] = cart
        request.session.modified = True
    return _render_cart(request)


@require_POST
@login_required
def search_customers_view(request):
    """Busca clientes por nombre, ID fiscal o teléfono (usado por HTMX)."""
    search_text = request.POST.get('customer_search', '').strip()

    # Si el campo de búsqueda está vacío, devolvemos una respuesta vacía para limpiar los resultados.
    if not search_text:
        return HttpResponse("")

    customers = Customer.objects.filter(
        Q(name__icontains=search_text) | Q(tax_id__icontains=search_text) | Q(phone__icontains=search_text)
    )[:5]  # Limitamos a 5 resultados para rendimiento

    return render(request, 'pos/partials/customer_search_results.html', {'customers': customers})


@require_POST
@login_required
def select_customer_view(request, customer_id):
    customer = get_object_or_404(Customer, id=customer_id)
    request.session['selected_customer_id'] = customer.id

    # Le pasamos el cliente a la plantilla
    context = {'customer': customer}

    # Usaremos una plantilla que devuelve DOS fragmentos:
    # 1. El cliente seleccionado.
    # 2. Un contenedor de resultados de búsqueda VACÍO.
    return render(request, 'pos/partials/customer_swap.html', context)


# --- VISTAS DE FLUJO DE PAGO ---
@login_required
@require_POST
def checkout_view(request):
    """Maneja la selección del método de pago y dirige al flujo de finalización o tarjeta."""
    payment_method = request.POST.get('payment_method', 'cash')
    request.session['payment_method'] = payment_method

    if payment_method == 'card':
        return redirect('credit_card_payment')
    else:
        return finalize_sale(request)


@login_required
def credit_card_payment_view(request):
    """Muestra la página de pago con tarjeta."""
    cart = request.session.get('cart', {})
    if not cart: return redirect('pos_main')

    total_amount = sum(decimal.Decimal(item['price']) * item.get('quantity', 1) for item in cart.values())
    context = {'total_amount': total_amount, 'limit': CARD_PAYMENT_LIMIT}
    return render(request, 'pos/credit_card_payment.html', context)


@login_required
@require_POST
def process_card_payment_view(request):
    """Procesa el pago con tarjeta (simulación) y verifica el límite."""
    cart = request.session.get('cart', {})
    total_amount = sum(decimal.Decimal(d['price']) * d['quantity'] for d in cart.values())

    if total_amount > decimal.Decimal(CARD_PAYMENT_LIMIT):
        messages.error(request, "El monto excede el límite permitido para pagos con tarjeta.")
        return redirect('payment_failed')

    return finalize_sale(request)


@login_required
def payment_failed_view(request):
    """Página de fallo de pago."""
    return render(request, 'pos/payment_failed.html')


@login_required
def sale_success_view(request, sale_id):
    """Página de éxito de la venta."""
    try:
        sale = get_object_or_404(Sale, id=sale_id)
        return render(request, 'pos/sale_success.html', {'sale': sale})
    except Sale.DoesNotExist:
        messages.error(request, "Venta no encontrada.")
        return redirect('pos_main')


# --- VISTAS DE GESTIÓN DE CAJA ---
@login_required
def open_session_view(request):
    """Abre una nueva sesión de caja."""
    if request.method == 'POST':
        starting_balance = decimal.Decimal(request.POST.get('starting_balance', 0) or 0)
        CashDrawerSession.objects.create(user=request.user, starting_balance=starting_balance)
        messages.success(request, f"Sesión de caja abierta con saldo inicial de ${starting_balance:.2f}.")
        return redirect('pos_main')
    return render(request, 'pos/open_session.html')


@login_required
def close_session_view(request):
    """Cierra la sesión de caja actual y la sesión del usuario."""
    try:
        active_session = CashDrawerSession.objects.get(user=request.user, end_time__isnull=True)
    except CashDrawerSession.DoesNotExist:
        messages.error(request, "No hay una sesión de caja activa para cerrar.")
        return redirect('pos_main')

    # Si el usuario envía el formulario (petición POST)
    if request.method == 'POST':
        # Actualizamos la sesión de caja en la base de datos
        active_session.end_time = timezone.now()
        active_session.ending_balance = decimal.Decimal(request.POST.get('ending_balance', 0) or 0)
        active_session.notes = request.POST.get('notes')
        active_session.save()

        # --- ¡ESTA ES LA LÓGICA DE CIERRE CORRECTA Y A PRUEBA DE ERRORES! ---

        messages.success(request, "Tu turno de caja ha sido cerrado exitosamente.")

        # Cerramos la sesión del usuario directamente en el backend.
        logout(request)

        # Redirigimos a la página de login.
        return redirect('login')

    else:  # Si es la primera visita (GET), preparamos el contexto para mostrar la página.
        sales = active_session.sales.all()
        cash_sales = sales.filter(payment_method='cash').aggregate(total=Sum('total_amount'))['total'] or 0
        card_sales = sales.filter(payment_method='card').aggregate(total=Sum('total_amount'))['total'] or 0
        expected_balance = active_session.starting_balance + cash_sales
        context = {
            'session': active_session,
            'total_sales_amount': cash_sales + card_sales,
            'cash_sales_amount': cash_sales,
            'card_sales_amount': card_sales,
            'expected_balance': expected_balance
        }
        return render(request, 'pos/close_session.html', context)


# --- VISTAS DE DEVOLUCIÓN ---

@login_required
def return_sale_search_view(request):
    sale_id = request.GET.get('sale_id')
    sale = None
    if sale_id:
        try:
            # Usamos prefetch_related para cargar todos los items y sus productos
            # en consultas eficientes, evitando el problema N+1.
            sale = Sale.objects.prefetch_related('items__product').get(id=sale_id)
        except Sale.DoesNotExist:
            messages.error(request, f"No se encontró ninguna venta con el ID {sale_id}.")

    return render(request, 'pos/return_sale.html', {'sale': sale})


@login_required
@require_POST
@transaction.atomic
def process_return_view(request, sale_id):
    original_sale = get_object_or_404(Sale, id=sale_id)

    items_to_return = []
    for sale_item in original_sale.items.all():
        try:
            quantity_to_return = int(request.POST.get(f'item_{sale_item.id}', 0))
            if 0 < quantity_to_return <= sale_item.quantity:
                items_to_return.append({'item': sale_item, 'quantity': quantity_to_return})
        except (ValueError, TypeError):
            continue  # Ignora si el valor no es un número

    if not items_to_return:
        messages.error(request, "No se seleccionó una cantidad válida para devolver.")
        return redirect('return_sale_search')

    sale_return = SaleReturn.objects.create(
        original_sale=original_sale,
        reason=request.POST.get('reason', '')
    )

    for data in items_to_return:
        sale_item = data['item']
        quantity = data['quantity']

        SaleReturnItem.objects.create(
            sale_return=sale_return,
            product=sale_item.product,
            quantity=quantity
        )

        # Devolvemos el stock al inventario de forma atómica
        sale_item.product.stock = F('stock') + quantity
        sale_item.product.save()

    messages.success(request, f"Devolución de la venta #{sale_id} procesada con éxito.")
    return redirect('return_sale_search')


# --- VISTAS DE GESTIÓN DE INVENTARIO ---

@staff_member_required
def product_list_view(request):
    """
    Muestra una lista de todos los productos para que el admin los gestione.
    """
    # Obtenemos todos los productos, ordenados por nombre
    products = Product.objects.all().order_by('name')

    context = {
        'products': products
    }
    return render(request, 'pos/product_list.html', context)


@staff_member_required
def product_create_view(request):
    """
    Maneja la creación de un nuevo producto.
    """
    if request.method == 'POST':
        # Si se envía el formulario, procesamos los datos
        form = ProductForm(request.POST)
        if form.is_valid():
            form.save()  # Guarda el nuevo producto en la base de datos
            messages.success(request, '¡Producto añadido con éxito!')
            return redirect('product_list')  # Redirige a la lista de productos
    else:
        # Si es la primera visita (GET), mostramos un formulario vacío
        form = ProductForm()

    context = {
        'form': form
    }
    return render(request, 'pos/product_form.html', context)


@staff_member_required
def product_update_view(request, pk):
    """
    Maneja la actualización de un producto existente.
    """
    # Obtenemos el producto que se va a editar
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        # Si se envía el formulario, lo rellenamos con los datos enviados Y con la instancia del producto
        form = ProductForm(request.POST, instance=product)
        if form.is_valid():
            form.save()  # Guarda los cambios en el producto existente
            messages.success(request, '¡Producto actualizado con éxito!')
            return redirect('product_list')
    else:
        # Si es la primera visita (GET), mostramos el formulario pre-rellenado con los datos del producto
        form = ProductForm(instance=product)

    context = {
        'form': form,
        'product': product,  # Pasamos el producto para poder mostrar su nombre en el título
    }
    # Reutilizamos la misma plantilla del formulario de creación
    return render(request, 'pos/product_form.html', context)


@staff_member_required
def product_delete_view(request, pk):
    """
    Maneja la eliminación de un producto.
    """
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        product.delete()  # Elimina el producto de la base de datos
        messages.success(request, '¡Producto eliminado con éxito!')
        return redirect('product_list')

    context = {
        'product': product
    }
    return render(request, 'pos/product_confirm_delete.html', context)


@staff_member_required
@require_POST  # Aseguramos que esta acción solo se pueda realizar vía POST por seguridad
def toggle_employee_status_view(request, pk):
    """
    Activa o desactiva la cuenta de un empleado.
    """
    # Buscamos al empleado, asegurándonos de no poder desactivar a un superusuario
    employee = get_object_or_404(User, pk=pk, is_superuser=False)

    # Invertimos el estado actual
    employee.is_active = not employee.is_active
    employee.save()

    # Añadimos un mensaje de confirmación
    status = "activado" if employee.is_active else "desactivado"
    messages.success(request, f"El usuario '{employee.username}' ha sido {status}.")

    # Redirigimos de vuelta a la lista de empleados
    return redirect('employee_list')
