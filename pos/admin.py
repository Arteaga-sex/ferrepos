# pos/admin.py

from django.contrib import admin
from django.db.models import Sum
from decimal import Decimal  # ¡Importa Decimal!
from .models import Product, Sale, SaleItem, Category, Supplier, CashDrawerSession, \
    Customer  # Importa el nuevo modelo Customer


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    # Campo 'reorder_level' añadido a la visualización de la lista
    list_display = ('name', 'sku', 'price', 'stock', 'category', 'reorder_level')
    list_filter = ('category', 'supplier')
    search_fields = ('name', 'sku')


@admin.register(CashDrawerSession)
class CashDrawerSessionAdmin(admin.ModelAdmin):
    list_display = ('user', 'start_time', 'end_time', 'starting_balance', 'get_total_cash_sales', 'ending_balance',
                    'get_difference')
    readonly_fields = ('user', 'start_time', 'end_time', 'get_total_cash_sales', 'get_difference')
    list_filter = ('user', 'start_time')

    def get_total_cash_sales(self, obj):
        """Calcula el total de ventas en efectivo para esta sesión."""
        if obj.end_time:  # Solo calcula si la sesión está cerrada
            cash_sales = obj.sales.filter(payment_method='cash').aggregate(total=Sum('total_amount'))['total']
            # Devolvemos un Decimal, o Decimal('0.00') si es None
            return cash_sales or Decimal('0.00')
        return "Sesión Abierta"

    get_total_cash_sales.short_description = 'Ventas en Efectivo'

    def get_difference(self, obj):
        """Calcula la diferencia entre lo esperado y lo contado."""
        # Aseguramos que ending_balance no sea None
        if obj.ending_balance is not None:
            cash_sales_total = self.get_total_cash_sales(obj)

            # Nos aseguramos de que solo operemos con números
            if isinstance(cash_sales_total, Decimal):
                # --- ¡AQUÍ ESTÁ LA CORRECCIÓN! ---
                # Todos los valores son ahora del tipo Decimal, por lo que la suma es segura.
                expected = obj.starting_balance + cash_sales_total
                difference = obj.ending_balance - expected
                return f"${difference:,.2f}"  # Formateamos el resultado
        return "N/A"  # No hay diferencia si no se ha cerrado

    get_difference.short_description = 'Diferencia'


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'tax_id', 'phone', 'email')
    search_fields = ('name', 'tax_id', 'phone', 'email')


# Registro simple de los demás modelos
admin.site.register(Category)
admin.site.register(Supplier)
admin.site.register(Sale)
admin.site.register(SaleItem)