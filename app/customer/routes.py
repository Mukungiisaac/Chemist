import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required
from werkzeug.utils import secure_filename
from app.models import Customer, db

customer = Blueprint('customer', __name__)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_photo(file):
    """Save uploaded photo and return the filename."""
    if file and file.filename and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        # Make filename unique using customer name prefix + original name
        upload_folder = os.path.join(current_app.root_path, 'static', 'uploads', 'customers')
        os.makedirs(upload_folder, exist_ok=True)
        # Avoid collisions by prepending a timestamp
        import time
        unique_filename = f"{int(time.time())}_{filename}"
        file.save(os.path.join(upload_folder, unique_filename))
        return unique_filename
    return None

@customer.route('/customers', methods=['GET', 'POST'])
@login_required
def index():
    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        email = request.form.get('email')
        address = request.form.get('address')

        photo_filename = None
        if 'photo' in request.files:
            photo_filename = save_photo(request.files['photo'])

        new_cust = Customer(name=name, phone=phone, email=email,
                            address=address, photo=photo_filename)
        db.session.add(new_cust)
        db.session.commit()
        flash('Customer added successfully!')
        return redirect(url_for('customer.index'))

    customers = Customer.query.all()
    selected_id = request.args.get('selected_id', type=int)
    if not customers:
        customers = [
            {'id': None, 'name': 'Eleanor Shellstrop', 'phone': '+254 712 345678', 'type': 'Gold', 'points': 1250, 'active': True, 'email': 'eleanor.s@example.com', 'address': '123 Nairobi Way', 'photo': None},
            {'id': None, 'name': 'Chidi Anagonye', 'phone': '+254 722 987654', 'type': 'Silver', 'points': 450, 'email': '', 'address': '', 'photo': None},
            {'id': None, 'name': 'Tahani Al-Jamil', 'phone': '+254 733 444555', 'type': 'Platinum', 'points': 5000, 'email': '', 'address': '', 'photo': None},
            {'id': None, 'name': 'Jason Mendoza', 'phone': '+254 700 222333', 'type': 'Bronze', 'points': 120, 'email': '', 'address': '', 'photo': None}
        ]
        selected_customer = customers[0]
    else:
        selected_customer = next((c for c in customers if c.id == selected_id), customers[0])

    history = [
        {'date': '2024-03-22', 'id': 'TXN-8821', 'items': 'Lisinopril 10mg, Vitamin C 500mg', 'total': 45.50, 'status': 'Completed'},
        {'date': '2024-03-15', 'id': 'TXN-8754', 'items': 'Amoxicillin 500mg, Cough Syrup', 'total': 32.20, 'status': 'Completed'},
        {'date': '2024-02-12', 'id': 'TXN-8612', 'items': 'Sunscreen SPF 50, Face Wash', 'total': 55.00, 'status': 'Completed'},
        {'date': '2024-01-20', 'id': 'TXN-8490', 'items': 'Pain Relief Patch (x3)', 'total': 12.99, 'status': 'Refunded'}
    ]
    return render_template('customer/index.html', customers=customers,
                           history=history, selected_customer=selected_customer)


@customer.route('/customer/delete/<int:id>', methods=['POST'])
@login_required
def delete(id):
    cust = Customer.query.get_or_404(id)
    # Remove photo file if it exists
    if cust.photo:
        photo_path = os.path.join(current_app.root_path, 'static', 'uploads', 'customers', cust.photo)
        if os.path.exists(photo_path):
            os.remove(photo_path)
    db.session.delete(cust)
    db.session.commit()
    flash('Customer deleted successfully!')
    return redirect(url_for('customer.index'))


@customer.route('/customer/edit/<int:id>', methods=['POST'])
@login_required
def edit(id):
    cust = Customer.query.get_or_404(id)
    cust.name = request.form.get('name') or cust.name
    cust.phone = request.form.get('phone') or cust.phone
    cust.email = request.form.get('email') or cust.email
    cust.address = request.form.get('address') or cust.address

    # Handle photo upload
    if 'photo' in request.files:
        new_photo = save_photo(request.files['photo'])
        if new_photo:
            # Delete old photo if it exists
            if cust.photo:
                old_path = os.path.join(current_app.root_path, 'static', 'uploads', 'customers', cust.photo)
                if os.path.exists(old_path):
                    os.remove(old_path)
            cust.photo = new_photo

    db.session.commit()
    flash('Customer profile updated successfully!')
    return redirect(url_for('customer.index', selected_id=id))
