from flask import Blueprint, render_template, request, jsonify, send_file
from flask_login import login_required, current_user
from app.models import Medicine, Sale, SaleItem, Customer, AppSetting, db
from datetime import datetime
from collections import defaultdict
from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

sales = Blueprint('sales', __name__)


def _build_sales_history_data(start_date_raw, end_date_raw, status_filter):
    sales_query = Sale.query
    try:
        if start_date_raw:
            start_date = datetime.strptime(start_date_raw, '%Y-%m-%d')
            sales_query = sales_query.filter(Sale.date >= start_date)
        if end_date_raw:
            end_date = datetime.strptime(end_date_raw, '%Y-%m-%d')
            sales_query = sales_query.filter(Sale.date < end_date.replace(hour=23, minute=59, second=59))
    except ValueError:
        pass

    raw_sales = sales_query.order_by(Sale.date.desc()).all()
    sales_list = []
    total_items_sold = 0
    total_revenue = 0.0
    total_buying = 0.0

    for sale in raw_sales:
        items_count = sum((item.quantity or 0) for item in (sale.items or []))
        buying_total = sum(((item.quantity or 0) * ((item.medicine.buying_price if item.medicine else 0) or 0)) for item in (sale.items or []))
        selling_total = float(sale.total_amount or 0)
        profit_loss = selling_total - buying_total
        status = 'completed' if items_count > 0 else 'not_sold'

        if status_filter in ('completed', 'not_sold') and status != status_filter:
            continue

        total_items_sold += items_count
        total_revenue += selling_total
        total_buying += buying_total
        sales_list.append({
            'sale': sale,
            'items_count': items_count,
            'selling_total': selling_total,
            'buying_total': buying_total,
            'profit_loss': profit_loss,
            'status': status,
        })

    summary = {
        'total_items_sold': total_items_sold,
        'total_revenue': total_revenue,
        'profit_loss': total_revenue - total_buying,
    }
    return sales_list, summary

@sales.route('/pos')
@login_required
def pos():
    selected_customer_id = request.args.get('customer_id', type=int)
    medicines = Medicine.query.filter(Medicine.quantity > 0).all()
    if not medicines:
        # Sample data if DB is empty
        medicines = [
            {'name': 'Amoxicillin 500mg', 'cat': 'Antibiotics', 'form': 'Capsule', 'buying_price': 1250.00, 'stock': 45, 'rx': True},
            {'name': 'Paracetamol 650mg', 'cat': 'Analgesics', 'form': 'Tablet', 'buying_price': 425.00, 'stock': 120, 'rx': False},
            {'name': 'Vitamin C 1000mg', 'cat': 'Vitamins', 'form': 'Effervescent', 'buying_price': 1800.00, 'stock': 12, 'rx': False, 'restock': True},
            {'name': 'Atorvastatin 20mg', 'cat': 'Cardiology', 'form': 'Tablet', 'buying_price': 2499.00, 'stock': 30, 'rx': True},
            {'name': 'Hydrocortisone 1%', 'cat': 'Dermatology', 'form': 'Cream', 'buying_price': 875.00, 'stock': 8, 'rx': False, 'restock': True},
            {'name': 'Ibuprofen 400mg', 'cat': 'Analgesics', 'form': 'Tablet', 'buying_price': 630.00, 'stock': 85, 'rx': False}
        ]
    return render_template('sales/pos.html', medicines=medicines, selected_customer_id=selected_customer_id)

@sales.route('/checkout', methods=['POST'])
@login_required
def checkout():
    data = request.get_json()
    items = data.get('items')
    customer_id = data.get('customer_id')
    total_amount = data.get('total_amount')
    discount = data.get('discount', 0)

    if not items:
        return jsonify({'success': False, 'message': 'Cart is empty'}), 400

    # Create Sale record
    receipt_id = f"RCP-{datetime.now().strftime('%y%m%d%H%M%S')}"
    new_sale = Sale(customer_id=customer_id, user_id=current_user.id,
                    total_amount=total_amount, tax=0, discount=discount,
                    receipt_id=receipt_id)
    db.session.add(new_sale)
    db.session.flush() # Get sale ID

    for item in items:
        medicine = Medicine.query.filter_by(name=item['name']).first()
        if medicine:
            if medicine.quantity < item['qty']:
                db.session.rollback()
                return jsonify({'success': False, 'message': f'Not enough stock for {medicine.name}'}), 400
            
            # Reduce stock
            medicine.quantity -= item['qty']
            
            # Create SaleItem record - use selling_price from cart
            sale_item = SaleItem(sale_id=new_sale.id, medicine_id=medicine.id,
                                 quantity=item['qty'], unit_price=item['selling_price'])
            db.session.add(sale_item)

    db.session.commit()
    return jsonify({'success': True, 'receipt_id': receipt_id})


@sales.route('/sales/delete/<int:id>', methods=['DELETE'])
@login_required
def delete_sale(id):
    sale = Sale.query.get(id)
    if not sale:
        return jsonify({'success': False, 'message': 'Sale not found'}), 404

    try:
        SaleItem.query.filter_by(sale_id=id).delete()
        db.session.delete(sale)
        db.session.commit()
        return jsonify({'success': True, 'message': 'Sale deleted successfully'})
    except Exception:
        db.session.rollback()
        return jsonify({'success': False, 'message': 'Failed to delete sale'}), 500

@sales.route('/sales-history')
@login_required
def history():
    start_date_raw = (request.args.get('start_date') or '').strip()
    end_date_raw = (request.args.get('end_date') or '').strip()
    status_filter = (request.args.get('status') or '').strip().lower()
    sales_list, summary = _build_sales_history_data(start_date_raw, end_date_raw, status_filter)
    return render_template('sales/history.html', sales=sales_list, summary=summary, status_filter=status_filter)


@sales.route('/sales-history/export/pdf')
@login_required
def export_history_pdf():
    start_date_raw = (request.args.get('start_date') or '').strip()
    end_date_raw = (request.args.get('end_date') or '').strip()
    status_filter = (request.args.get('status') or '').strip().lower()
    sales_rows, summary = _build_sales_history_data(start_date_raw, end_date_raw, status_filter)

    pharmacy_name = AppSetting.get_value('pharmacy_name', 'Chemist POS')
    currency_symbol = AppSetting.get_value('currency_symbol', 'Ksh')
    logo_path = r"C:\Users\iTech Studio\.cursor\projects\c-Users-iTech-Studio-Desktop-Chemist\assets\c__Users_iTech_Studio_AppData_Roaming_Cursor_User_workspaceStorage_2179621c8d62a83e8df23ae272f4079b_images_image-fe08b57a-b46f-4df5-bcc4-d60386dec087.png"
    pdf_buffer = BytesIO()
    pdf = canvas.Canvas(pdf_buffer, pagesize=A4)
    page_width, page_height = A4
    left_margin = 16 * mm
    right_margin = page_width - 16 * mm
    bottom_margin = 18 * mm
    generated_on = datetime.now()
    page_number = 1

    period_text = 'All dates'
    if start_date_raw or end_date_raw:
        period_text = f"{start_date_raw or 'Start'} to {end_date_raw or 'Now'}"

    total_amount = float(summary['total_revenue'])
    total_items = int(summary['total_items_sold'])
    total_buying = total_amount - float(summary['profit_loss'])
    total_profit_loss = float(summary['profit_loss'])
    avg_sale = (total_amount / len(sales_rows)) if sales_rows else 0
    avg_items_per_sale = (total_items / len(sales_rows)) if sales_rows else 0

    daily_metrics = defaultdict(lambda: {'items': 0, 'revenue': 0.0})
    for row in sales_rows:
        sale = row['sale']
        day_key = sale.date.strftime('%Y-%m-%d')
        daily_metrics[day_key]['items'] += row['items_count']
        daily_metrics[day_key]['revenue'] += float(row['selling_total'] or 0)
    trend_points = sorted(daily_metrics.items())[-7:]

    col_date = left_margin
    col_receipt = left_margin + 27 * mm
    col_customer = left_margin + 60 * mm
    col_cashier = left_margin + 119 * mm
    col_items = left_margin + 154 * mm
    col_total = right_margin

    def draw_footer():
        footer_y = bottom_margin - 8 * mm
        footer_height = 10 * mm
        pdf.setFillColor(colors.HexColor('#F8FAFC'))
        pdf.roundRect(left_margin, footer_y, right_margin - left_margin, footer_height, 2 * mm, fill=1, stroke=0)
        pdf.setStrokeColor(colors.HexColor('#E5E7EB'))
        pdf.roundRect(left_margin, footer_y, right_margin - left_margin, footer_height, 2 * mm, fill=0, stroke=1)

        pdf.setFont('Helvetica', 7.5)
        pdf.setFillColor(colors.HexColor('#64748B'))
        pdf.drawString(left_margin + 3 * mm, footer_y + 6.2 * mm, f'Generated by {pharmacy_name}')
        pdf.drawCentredString((left_margin + right_margin) / 2, footer_y + 6.2 * mm, f'Sales Analytics Report | {generated_on.strftime("%Y-%m-%d %H:%M")}')
        pdf.drawRightString(right_margin - 3 * mm, footer_y + 6.2 * mm, f'Page {page_number}')

    def draw_table_header(y_pos):
        pdf.setFillColor(colors.HexColor('#E2E8F0'))
        pdf.roundRect(left_margin, y_pos - 6.5 * mm, right_margin - left_margin, 7.5 * mm, 1.5 * mm, fill=1, stroke=0)
        pdf.setFillColor(colors.HexColor('#334155'))
        pdf.setFont('Helvetica-Bold', 8)
        pdf.drawString(col_date + 1 * mm, y_pos - 4 * mm, 'DATE')
        pdf.drawString(col_receipt + 1 * mm, y_pos - 4 * mm, 'RECEIPT')
        pdf.drawString(col_customer + 1 * mm, y_pos - 4 * mm, 'CUSTOMER')
        pdf.drawString(col_cashier + 1 * mm, y_pos - 4 * mm, 'CASHIER')
        pdf.drawString(col_items + 1 * mm, y_pos - 4 * mm, 'ITEMS')
        pdf.drawRightString(col_total, y_pos - 4 * mm, 'TOTAL')
        return y_pos - 9 * mm

    def draw_page_header():
        y_pos = page_height - 20 * mm
        # Use provided logo with fallback mark when unavailable.
        try:
            pdf.drawImage(logo_path, left_margin + 1 * mm, y_pos - 9 * mm, width=13 * mm, height=13 * mm, preserveAspectRatio=True, mask='auto')
        except Exception:
            pdf.setFillColor(colors.HexColor('#0EA5E9'))
            pdf.circle(left_margin + 8 * mm, y_pos - 2 * mm, 5 * mm, fill=1, stroke=0)
            pdf.setFillColor(colors.white)
            pdf.setFont('Helvetica-Bold', 12)
            pdf.drawCentredString(left_margin + 8 * mm, y_pos - 4 * mm, '+')

        pdf.setFillColor(colors.HexColor('#111827'))
        pdf.setFont('Helvetica-Bold', 16)
        pdf.drawString(left_margin + 17 * mm, y_pos, f'{pharmacy_name} - Sales Report')
        y_pos -= 7 * mm

        pdf.setFont('Helvetica', 9)
        pdf.setFillColor(colors.HexColor('#6B7280'))
        pdf.drawString(left_margin + 17 * mm, y_pos, f'Period: {period_text}')
        pdf.drawRightString(right_margin, y_pos, f'Generated: {generated_on.strftime("%Y-%m-%d %H:%M")}')
        y_pos -= 8 * mm

        summary_height = 12 * mm
        summary_width = right_margin - left_margin
        summary_y = y_pos - 14 * mm
        pdf.setFillColor(colors.HexColor('#F8FAFC'))
        pdf.roundRect(left_margin, summary_y, summary_width, summary_height, 3 * mm, fill=1, stroke=0)
        pdf.setFillColor(colors.HexColor('#0F172A'))
        pdf.setFont('Helvetica-Bold', 8.7)
        summary_cells = [
            f'Transactions: {len(sales_rows)}',
            f'Items Sold: {total_items}',
            f'Total Revenue: {currency_symbol} {total_amount:,.2f}',
            f'Profit/Loss: {currency_symbol} {total_profit_loss:,.2f}',
        ]
        cell_width = summary_width / len(summary_cells)
        for idx, label in enumerate(summary_cells):
            cell_left = left_margin + idx * cell_width
            max_text_width = cell_width - 4 * mm
            lines = simpleSplit(label, 'Helvetica-Bold', 8.7, max_text_width)
            text = lines[0] if lines else label
            pdf.drawString(cell_left + 2 * mm, summary_y + 4.3 * mm, text)
        y_pos = summary_y - 4 * mm

        # Tiny KPI legend color system for visual scanning.
        legend_items = [
            ('Transactions', '#2563EB'),
            ('Items Sold', '#0EA5E9'),
            ('Revenue', '#16A34A'),
            ('Average Sale', '#7C3AED'),
            ('Analytics', '#F59E0B'),
        ]
        legend_box_height = 10 * mm
        legend_box_y = y_pos - legend_box_height
        pdf.setFillColor(colors.HexColor('#FFFFFF'))
        pdf.roundRect(left_margin, legend_box_y, right_margin - left_margin, legend_box_height, 2 * mm, fill=1, stroke=0)
        pdf.setStrokeColor(colors.HexColor('#E2E8F0'))
        pdf.roundRect(left_margin, legend_box_y, right_margin - left_margin, legend_box_height, 2 * mm, fill=0, stroke=1)

        legend_x = left_margin + 3 * mm
        legend_y = legend_box_y + 6.4 * mm
        legend_row_step = (right_margin - left_margin - 10 * mm) / max(len(legend_items), 1)
        pdf.setFont('Helvetica', 8)
        for label, color_hex in legend_items:
            pdf.setFillColor(colors.HexColor(color_hex))
            pdf.circle(legend_x, legend_y, 1.5 * mm, fill=1, stroke=0)
            pdf.setFillColor(colors.HexColor('#475569'))
            pdf.drawString(legend_x + 3.5 * mm, legend_y - 1.2 * mm, label)
            legend_x += legend_row_step

        pdf.setFont('Helvetica-Bold', 7.8)
        pdf.setFillColor(colors.HexColor('#92400E'))
        pdf.drawRightString(right_margin - 3 * mm, legend_box_y + 2.4 * mm, f'Analytics: {avg_items_per_sale:.2f} items/sale')

        y_pos = legend_box_y - 4 * mm

        # Grouped bar chart: Items Sold vs Revenue (last up to 7 days).
        chart_left = left_margin
        chart_top = y_pos
        chart_height = 28 * mm
        chart_width = right_margin - left_margin
        chart_bottom = chart_top - chart_height

        pdf.setFillColor(colors.HexColor('#F8FAFC'))
        pdf.roundRect(chart_left, chart_bottom, chart_width, chart_height, 2 * mm, fill=1, stroke=0)
        pdf.setStrokeColor(colors.HexColor('#E2E8F0'))
        pdf.roundRect(chart_left, chart_bottom, chart_width, chart_height, 2 * mm, fill=0, stroke=1)
        pdf.setFillColor(colors.HexColor('#334155'))
        pdf.setFont('Helvetica-Bold', 8)
        pdf.drawString(chart_left + 2.5 * mm, chart_top - 3.2 * mm, 'Items Sold vs Revenue (Daily Trend)')
        pdf.setFont('Helvetica', 7)
        pdf.setFillColor(colors.HexColor('#64748B'))
        pdf.drawRightString(right_margin - 2.5 * mm, chart_top - 3.2 * mm, f'Revenue shown as {currency_symbol}')

        plot_left = chart_left + 8 * mm
        plot_right = right_margin - 6 * mm
        plot_bottom = chart_bottom + 5.5 * mm
        plot_top = chart_top - 8 * mm
        plot_width = plot_right - plot_left
        plot_height = plot_top - plot_bottom

        pdf.setStrokeColor(colors.HexColor('#E5E7EB'))
        pdf.line(plot_left, plot_bottom, plot_right, plot_bottom)
        pdf.line(plot_left, plot_bottom, plot_left, plot_top)

        if trend_points:
            max_items = max(point['items'] for _, point in trend_points) or 1
            max_revenue = max(point['revenue'] for _, point in trend_points) or 1
            group_width = plot_width / max(len(trend_points), 1)
            bar_gap = 0.8 * mm
            bar_width = min(4.5 * mm, max((group_width - bar_gap * 3) / 2, 1.8 * mm))

            for idx, (day_key, metrics) in enumerate(trend_points):
                group_x = plot_left + idx * group_width + (group_width - (2 * bar_width + bar_gap)) / 2
                items_height = (metrics['items'] / max_items) * plot_height
                revenue_height = (metrics['revenue'] / max_revenue) * plot_height

                pdf.setFillColor(colors.HexColor('#2563EB'))
                pdf.rect(group_x, plot_bottom, bar_width, items_height, fill=1, stroke=0)

                pdf.setFillColor(colors.HexColor('#16A34A'))
                pdf.rect(group_x + bar_width + bar_gap, plot_bottom, bar_width, revenue_height, fill=1, stroke=0)

                pdf.setFillColor(colors.HexColor('#64748B'))
                pdf.setFont('Helvetica', 6)
                pdf.drawCentredString(group_x + bar_width, plot_bottom - 2.7 * mm, day_key[5:])

            # Legend for chart series.
            legend_base_x = plot_left + 1 * mm
            legend_y = plot_top + 1.2 * mm
            pdf.setFillColor(colors.HexColor('#2563EB'))
            pdf.rect(legend_base_x, legend_y, 2.6 * mm, 2.2 * mm, fill=1, stroke=0)
            pdf.setFillColor(colors.HexColor('#475569'))
            pdf.setFont('Helvetica', 6.8)
            pdf.drawString(legend_base_x + 3.5 * mm, legend_y + 0.1 * mm, 'Items Sold')

            legend_base_x += 27 * mm
            pdf.setFillColor(colors.HexColor('#16A34A'))
            pdf.rect(legend_base_x, legend_y, 2.6 * mm, 2.2 * mm, fill=1, stroke=0)
            pdf.setFillColor(colors.HexColor('#475569'))
            pdf.drawString(legend_base_x + 3.5 * mm, legend_y + 0.1 * mm, 'Revenue')
        else:
            pdf.setFillColor(colors.HexColor('#94A3B8'))
            pdf.setFont('Helvetica', 8)
            pdf.drawCentredString((plot_left + plot_right) / 2, (plot_bottom + plot_top) / 2, 'No sales data available for chart')

        y_pos = chart_bottom - 6 * mm
        return draw_table_header(y_pos)

    y = draw_page_header()
    row_index = 0
    pdf.setFont('Helvetica', 8)

    for row in sales_rows:
        sale = row['sale']
        row_height = 5.8 * mm
        if y < bottom_margin + 12 * mm:
            draw_footer()
            pdf.showPage()
            page_number += 1
            y = draw_page_header()
            pdf.setFont('Helvetica', 8)

        if row_index % 2 == 0:
            pdf.setFillColor(colors.HexColor('#F8FAFC'))
            pdf.rect(left_margin, y - 1.7 * mm, right_margin - left_margin, row_height, fill=1, stroke=0)

        customer_name = sale.customer.name if sale.customer else 'Walk-in Customer'
        cashier_name = sale.user.username if sale.user else 'Unknown'
        item_count = row['items_count']
        date_text = sale.date.strftime('%Y-%m-%d')

        customer_lines = simpleSplit(customer_name, 'Helvetica', 8, 56 * mm)
        customer_display = customer_lines[0] if customer_lines else customer_name
        cashier_lines = simpleSplit(cashier_name, 'Helvetica', 8, 30 * mm)
        cashier_display = cashier_lines[0] if cashier_lines else cashier_name

        pdf.setFillColor(colors.HexColor('#111827'))
        pdf.drawString(col_date + 1 * mm, y, date_text)
        pdf.drawString(col_receipt + 1 * mm, y, sale.receipt_id or '-')
        pdf.drawString(col_customer + 1 * mm, y, customer_display)
        pdf.drawString(col_cashier + 1 * mm, y, cashier_display)
        pdf.drawString(col_items + 1 * mm, y, str(item_count))
        pdf.drawRightString(col_total, y, f'{currency_symbol} {row["selling_total"]:,.2f}')

        y -= row_height
        pdf.setStrokeColor(colors.HexColor('#F1F5F9'))
        pdf.line(left_margin, y + 1.8 * mm, right_margin, y + 1.8 * mm)
        row_index += 1

    y -= 4 * mm
    pdf.setFillColor(colors.HexColor('#E2E8F0'))
    pdf.roundRect(left_margin, y - 5 * mm, right_margin - left_margin, 8 * mm, 1.5 * mm, fill=1, stroke=0)
    pdf.setFont('Helvetica-Bold', 10)
    pdf.setFillColor(colors.HexColor('#0F172A'))
    pdf.drawString(left_margin + 3 * mm, y - 0.5 * mm, 'Grand Total')
    pdf.drawRightString(right_margin - 2 * mm, y - 0.5 * mm, f'{currency_symbol} {total_amount:,.2f}')
    draw_footer()

    pdf.save()
    pdf_buffer.seek(0)
    filename = f"sales_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return send_file(pdf_buffer, as_attachment=True, download_name=filename, mimetype='application/pdf')
