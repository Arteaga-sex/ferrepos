# pos/reports.py

from django.http import HttpResponse
from openpyxl import Workbook
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch


def generate_excel_report(sales):
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="reporte_de_ventas.xlsx"'

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Ventas'

    # Escribir cabeceras
    headers = ['ID Venta', 'Fecha', 'Vendedor', 'Método de Pago', 'Total']
    sheet.append(headers)

    # Escribir datos
    for sale in sales:
        sheet.append([
            sale.id,
            sale.created_at.strftime('%Y-%m-%d %H:%M'),
            sale.user.username,
            sale.get_payment_method_display(),
            sale.total_amount,
        ])

    workbook.save(response)
    return response


def generate_pdf_report(sales):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="reporte_de_ventas.pdf"'

    p = canvas.Canvas(response, pagesize=letter)
    width, height = letter

    p.drawString(inch, height - 0.5 * inch, "Reporte de Ventas")

    y = height - 1 * inch
    headers = ['ID', 'Fecha', 'Vendedor', 'Método', 'Total']

    # Dibujar cabeceras
    x_positions = [inch, 2 * inch, 4 * inch, 5.5 * inch, 7 * inch]
    for i, header in enumerate(headers):
        p.drawString(x_positions[i], y, header)

    y -= 0.25 * inch

    # Dibujar datos
    for sale in sales:
        data = [
            str(sale.id),
            sale.created_at.strftime('%d/%m/%y %H:%M'),
            sale.user.username,
            sale.get_payment_method_display(),
            f"${sale.total_amount}",
        ]
        for i, item in enumerate(data):
            p.drawString(x_positions[i], y, item)
        y -= 0.25 * inch
        if y < inch:  # Salto de página si se acaba el espacio
            p.showPage()
            y = height - 1 * inch

    p.save()
    return response