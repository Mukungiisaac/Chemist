from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from datetime import datetime
from sqlalchemy import or_

inventory = Blueprint('inventory', __name__)


def _safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

@inventory.route('/inventory', methods=['GET', 'POST'])
@login_required
def index():
    from app.models import Medicine

    if request.method == 'POST':
        from app.models import db
        name = request.form.get('name')
        category = request.form.get('category')
        buying_price = _safe_float(request.form.get('buying_price'))
        quantity = _safe_int(request.form.get('quantity'))
        expiry_date_str = request.form.get('expiry_date')
        supplier = request.form.get('supplier')
        sku = request.form.get('sku') or f"MED-{(name or 'MED')[:3].upper()}-{datetime.now().strftime('%M%S')}"

        if not name or buying_price is None or quantity is None:
            flash('Please provide valid medicine name, quantity, and buying price.')
            return redirect(url_for('inventory.index'))

        expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d').date() if expiry_date_str else None

        new_med = Medicine(name=name, category=category, buying_price=buying_price,
                          quantity=quantity, expiry_date=expiry_date, supplier=supplier, sku=sku)
        db.session.add(new_med)
        db.session.commit()
        flash('Medicine added successfully!')
        return redirect(url_for('inventory.index'))

    query_text = (request.args.get('q') or '').strip()
    selected_category = (request.args.get('category') or '').strip()
    selected_status = (request.args.get('status') or '').strip().lower()

    medicines_query = Medicine.query
    if query_text:
        pattern = f"%{query_text}%"
        medicines_query = medicines_query.filter(
            or_(
                Medicine.name.ilike(pattern),
                Medicine.sku.ilike(pattern),
                Medicine.category.ilike(pattern),
                Medicine.supplier.ilike(pattern),
            )
        )
    if selected_category:
        medicines_query = medicines_query.filter(Medicine.category == selected_category)
    if selected_status == 'out':
        medicines_query = medicines_query.filter(Medicine.quantity <= 0)
    elif selected_status == 'low':
        medicines_query = medicines_query.filter(Medicine.quantity > 0, Medicine.quantity <= 15)
    elif selected_status == 'in':
        medicines_query = medicines_query.filter(Medicine.quantity > 15)

    medicines = medicines_query.order_by(Medicine.name.asc()).all()
    if not medicines and not (query_text or selected_category or selected_status):
        # Provide sample data if DB is empty for the first time
        medicines = [
            {'id': None, 'name': 'Amoxicillin 500mg', 'sku': 'AMX-500-CP', 'cat': 'Antibiotics', 'buying_price': 1250.00, 'stock': 450, 'exp': '2025-12-15', 'status': 'ok'},
            {'id': None, 'name': 'Paracetamol 650mg', 'sku': 'PCM-650-TB', 'cat': 'Analgesics', 'buying_price': 210.00, 'stock': 12, 'exp': '2024-05-20', 'status': 'low'},
            {'id': None, 'name': 'Lisinopril 10mg', 'sku': 'LSN-10-TB', 'cat': 'Hypertension', 'buying_price': 840.00, 'stock': 85, 'exp': '2025-08-10', 'status': 'ok'},
            {'id': None, 'name': 'Insulin Glargine', 'sku': 'INS-GL-VL', 'cat': 'Diabetes', 'buying_price': 4500.00, 'stock': 4, 'exp': '2024-06-05', 'status': 'low'}
        ]
    categories = [row[0] for row in Medicine.query.with_entities(Medicine.category).distinct().order_by(Medicine.category).all() if row[0]]
    return render_template(
        'inventory/index.html',
        medicines=medicines,
        categories=categories,
        query_text=query_text,
        selected_category=selected_category,
        selected_status=selected_status,
    )

@inventory.route('/inventory/delete/<int:id>', methods=['POST'])
@login_required
def delete(id):
    from app.models import Medicine, db
    med = Medicine.query.get_or_404(id)
    db.session.delete(med)
    db.session.commit()
    flash('Medicine deleted successfully!')
    return redirect(url_for('inventory.index'))

@inventory.route('/inventory/edit/<int:id>', methods=['POST'])
@login_required
def edit(id):
    from app.models import Medicine, db
    med = Medicine.query.get_or_404(id)
    med.name = request.form.get('name')
    med.category = request.form.get('category')
    med.buying_price = float(request.form.get('buying_price'))
    med.quantity = int(request.form.get('quantity'))
    expiry_date_str = request.form.get('expiry_date')
    if expiry_date_str:
        med.expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d').date()
    med.supplier = request.form.get('supplier')
    db.session.commit()
    flash('Medicine updated successfully!')
    return redirect(url_for('inventory.index'))
