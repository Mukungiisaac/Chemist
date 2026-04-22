from flask import Flask
from flask_login import LoginManager, login_required
from app.models import db, User, AppSetting
from config import Config

login_manager = LoginManager()
login_manager.login_view = 'auth.login'

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)

    @app.context_processor
    def inject_theme_settings():
        return {
            'ui_theme': {
                'primary': AppSetting.get_value('primary_color', '#0ea5e9'),
                'primary_dark': AppSetting.get_value('primary_color_dark', '#0284c7'),
                'primary_soft': AppSetting.get_value('primary_color_soft', '#e0f2fe'),
                'success': AppSetting.get_value('success_color', '#10b981'),
                'danger': AppSetting.get_value('danger_color', '#f43f5e'),
            }
        }

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    from app.auth.routes import auth as auth_bp
    app.register_blueprint(auth_bp)

    from app.inventory.routes import inventory as inventory_bp
    app.register_blueprint(inventory_bp)

    from app.sales.routes import sales as sales_bp
    app.register_blueprint(sales_bp)

    from app.customer.routes import customer as customer_bp
    app.register_blueprint(customer_bp)

    from app.settings.routes import settings as settings_bp
    app.register_blueprint(settings_bp)

    # Main dashboard route
    @app.route('/')
    @app.route('/dashboard')
    @login_required
    def dashboard():
        from flask import render_template
        from datetime import datetime
        
        # Sample data for the dashboard
        date_today = datetime.now().strftime("%B %d, %Y")
        top_products = [
            {'name': 'Metformin 850mg', 'val': 85},
            {'name': 'Atorvastatin 20mg', 'val': 70},
            {'name': 'Lisinopril 10mg', 'val': 45}
        ]
        alerts = [
            {'name': 'Insulin Glargine', 'batch': 'BN-9821', 'days': 7, 'color': 'rose'},
            {'name': 'Clopidogrel 75mg', 'batch': 'BN-4432', 'days': 12, 'color': 'rose'},
            {'name': 'Azithromycin 250mg', 'batch': 'BN-1109', 'days': 24, 'color': 'orange'},
            {'name': 'Cetirizine Syrup', 'batch': 'BN-8871', 'days': 28, 'color': 'orange'}
        ]
        
        return render_template('admin/dashboard.html', 
                             date_today=date_today, 
                             top_products=top_products, 
                             alerts=alerts)

    return app
