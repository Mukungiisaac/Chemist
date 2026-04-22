from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from app.models import AppSetting, db
import re

settings = Blueprint('settings', __name__)

SETTING_DEFAULTS = {
    'pharmacy_name': 'Chemist POS',
    'currency_symbol': 'Ksh',
    'currency_code': 'KES',
    'tax_rate': '0.00',
    'low_stock_threshold': '15',
    'receipt_prefix': 'RCP',
    'primary_color': '#0ea5e9',
    'primary_color_dark': '#0284c7',
    'primary_color_soft': '#e0f2fe',
    'success_color': '#10b981',
    'danger_color': '#f43f5e',
}


def _setting_value(key):
    return AppSetting.get_value(key, SETTING_DEFAULTS[key])

HEX_COLOR_REGEX = re.compile(r'^#[0-9a-fA-F]{6}$')


@settings.route('/settings', methods=['GET', 'POST'])
@login_required
def index():
    if request.method == 'POST':
        pharmacy_name = (request.form.get('pharmacy_name') or '').strip()
        currency_symbol = (request.form.get('currency_symbol') or '').strip()
        currency_code = (request.form.get('currency_code') or '').strip().upper()
        tax_rate_raw = (request.form.get('tax_rate') or '').strip()
        low_stock_raw = (request.form.get('low_stock_threshold') or '').strip()
        receipt_prefix = (request.form.get('receipt_prefix') or '').strip().upper()
        primary_color = (request.form.get('primary_color') or '').strip()
        primary_color_dark = (request.form.get('primary_color_dark') or '').strip()
        primary_color_soft = (request.form.get('primary_color_soft') or '').strip()
        success_color = (request.form.get('success_color') or '').strip()
        danger_color = (request.form.get('danger_color') or '').strip()

        if not pharmacy_name or not currency_symbol or not currency_code or not receipt_prefix:
            flash('Please fill in all required settings fields.')
            return redirect(url_for('settings.index'))

        try:
            tax_rate = float(tax_rate_raw)
            low_stock_threshold = int(low_stock_raw)
            if tax_rate < 0 or low_stock_threshold < 0:
                raise ValueError
        except ValueError:
            flash('Tax rate and low stock threshold must be valid positive numbers.')
            return redirect(url_for('settings.index'))

        color_values = [primary_color, primary_color_dark, primary_color_soft, success_color, danger_color]
        if not all(HEX_COLOR_REGEX.match(color) for color in color_values):
            flash('Theme colors must be valid hex values like #0ea5e9.')
            return redirect(url_for('settings.index'))

        AppSetting.set_value('pharmacy_name', pharmacy_name)
        AppSetting.set_value('currency_symbol', currency_symbol)
        AppSetting.set_value('currency_code', currency_code)
        AppSetting.set_value('tax_rate', f'{tax_rate:.2f}')
        AppSetting.set_value('low_stock_threshold', str(low_stock_threshold))
        AppSetting.set_value('receipt_prefix', receipt_prefix)
        AppSetting.set_value('primary_color', primary_color)
        AppSetting.set_value('primary_color_dark', primary_color_dark)
        AppSetting.set_value('primary_color_soft', primary_color_soft)
        AppSetting.set_value('success_color', success_color)
        AppSetting.set_value('danger_color', danger_color)
        db.session.commit()

        flash('Settings saved successfully.')
        return redirect(url_for('settings.index'))

    settings_values = {key: _setting_value(key) for key in SETTING_DEFAULTS}
    return render_template('settings/index.html', settings_values=settings_values)
