# pos/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.pos_view, name='pos_main'),  # Esto hace que /pos/ muestre el POS
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('sales-report/', views.sales_report_view, name='sales_report'),
    path('add-product/', views.add_product_view, name='add_product'),
    path('checkout/', views.checkout_view, name='checkout'),
    path('open-session/', views.open_session_view, name='open_session'),
    path('close-session/', views.close_session_view, name='close_session'),
    path('remove-from-cart/<str:sku>/', views.remove_from_cart_view, name='remove_from_cart'),
    path('payment/credit-card/', views.credit_card_payment_view, name='credit_card_payment'),
    path('payment/process/', views.process_card_payment_view, name='process_card_payment'),
    path('payment/failed/', views.payment_failed_view, name='payment_failed'),
    path('sale/success/<int:sale_id>/', views.sale_success_view, name='sale_success'),
    path('search-customers/', views.search_customers_view, name='search_customers'),
    path('select-customer/<int:customer_id>/', views.select_customer_view, name='select_customer'),
    path('returns/', views.return_sale_search_view, name='return_sale_search'),
    path('returns/process/<int:sale_id>/', views.process_return_view, name='process_return'),
    path('products/', views.product_list_view, name='product_list'),
    path('products/add/', views.product_create_view, name='product_add'),
    # ¡NUEVA URL PARA EDITAR PRODUCTOS!
    # <int:pk> captura el número (ID) del producto de la URL
    path('products/<int:pk>/edit/', views.product_update_view, name='product_edit'),
    path('products/<int:pk>/delete/', views.product_delete_view, name='product_delete'),
    path('employees/', views.employee_list_view, name='employee_list'),
    path('employees/add/', views.employee_create_view, name='employee_add'),
    path('employees/<int:pk>/toggle-status/', views.toggle_employee_status_view, name='employee_toggle_status'),

]