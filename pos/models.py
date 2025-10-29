# pos/models.py

from django.db import models
from django.conf import settings  # Importante para relacionar con el usuario


# --- MODELOS DE INFRAESTRUCTURA ---

class Category(models.Model):
    name = models.CharField(max_length=100, verbose_name="Nombre")

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Categories"


class Supplier(models.Model):
    name = models.CharField(max_length=150, verbose_name="Nombre del Proveedor")

    def __str__(self):
        return self.name


# --- MODELO DE PRODUCTO ---
class Product(models.Model):
    name = models.CharField(max_length=200, verbose_name="Nombre")
    sku = models.CharField(max_length=100, unique=True, verbose_name="SKU / Código")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Precio de Venta")

    cost = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Precio de Costo", null=True, blank=True)
    stock = models.PositiveIntegerField(default=0, verbose_name="Cantidad en Stock")
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Categoría")
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Proveedor")

    # --- NUEVO CAMPO PARA NIVEL DE REORDEN ---
    reorder_level = models.PositiveIntegerField(default=5, verbose_name="Nivel de Reorden")

    def __str__(self):
        return self.name


# --- MODELO DE SESIÓN DE CAJA ---

class CashDrawerSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="Cajero")
    start_time = models.DateTimeField(auto_now_add=True, verbose_name="Hora de Apertura")
    end_time = models.DateTimeField(null=True, blank=True, verbose_name="Hora de Cierre")
    starting_balance = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Fondo Inicial")
    ending_balance = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                         verbose_name="Saldo de Cierre")
    notes = models.TextField(blank=True, verbose_name="Notas")

    def __str__(self):
        return f"Sesión de {self.user.username} - {self.start_time.strftime('%d/%m/%Y %H:%M')}"


# --- MODELOS DE VENTA ---

class Customer(models.Model):
    name = models.CharField(max_length=200, verbose_name="Nombre o Razón Social")
    tax_id = models.CharField(max_length=20, blank=True, verbose_name="RUC / Cédula")
    phone = models.CharField(max_length=20, blank=True, verbose_name="Teléfono")
    email = models.EmailField(blank=True, verbose_name="Email")

    def __str__(self):
        return self.name


class Sale(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="Vendedor")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Monto Total")
    cash_drawer_session = models.ForeignKey(CashDrawerSession, on_delete=models.PROTECT, related_name='sales')

    # Campo de cliente añadido previamente
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Cliente")

    # Campo para Método de Pago
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Efectivo'),
        ('card', 'Tarjeta'),
    ]
    payment_method = models.CharField(
        max_length=10,
        choices=PAYMENT_METHOD_CHOICES,
        default='cash',
        verbose_name="Método de Pago"
    )

    def __str__(self):
        return f"Venta #{self.id} - {self.user.username}"


class SaleItem(models.Model):
    """Ítem específico dentro de una venta."""
    sale = models.ForeignKey(Sale, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(verbose_name="Cantidad")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Precio")  # Precio al momento de la venta

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"


# --- NUEVOS MODELOS PARA DEVOLUCIONES ---

class SaleReturn(models.Model):
    original_sale = models.ForeignKey(Sale, on_delete=models.CASCADE, verbose_name="Venta Original")
    returned_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Devolución")
    reason = models.TextField(blank=True, verbose_name="Motivo")
    # El monto total devuelto se podría calcular a partir de los items.

    def __str__(self):
        return f"Devolución de la Venta #{self.original_sale.id}"

class SaleReturnItem(models.Model):
    sale_return = models.ForeignKey(SaleReturn, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(verbose_name="Cantidad Devuelta")

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"


# pos/models.py
class SystemConfiguration(models.Model):
    key = models.CharField(max_length=50, unique=True)
    value = models.CharField(max_length=255)

    def __str__(self):
        return self.key