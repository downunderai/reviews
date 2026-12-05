from flask import Flask, render_template, request, redirect, url_for, abort, session, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os
import json
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///feedback.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 8 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

class Business(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True)
    password_hash = db.Column(db.String(200))
    logo_url = db.Column(db.String(500))
    accent_color = db.Column(db.String(7), default='#005841')
    review_platforms = db.Column(db.Text, default='{}')
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    feedbacks = db.relationship('Feedback', backref='business', lazy=True)

    def get_platforms(self):
        try:
            return json.loads(self.review_platforms or '{}')
        except:
            return {}

    def set_platforms(self, platforms_dict):
        self.review_platforms = json.dumps(platforms_dict)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Feedback(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    business_id = db.Column(db.Integer, db.ForeignKey('business.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    customer_name = db.Column(db.String(100))
    customer_email = db.Column(db.String(120))
    customer_phone = db.Column(db.String(20))
    marketing_permission = db.Column(db.Boolean, default=False)
    photo_filename = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='new')
    public_requested = db.Column(db.Boolean, default=False)
    internal_notes = db.Column(db.Text)
    resolution_action = db.Column(db.Text)
    resolved_at = db.Column(db.DateTime)

with app.app_context():
    db.create_all()
    # Create admin if none exists
    if not Business.query.filter_by(is_admin=True).first():
        admin = Business(
            name="Admin",
            slug="admin",
            email="admin@example.com",
            is_admin=True,
            accent_color="#005841"
        )
        admin.set_password("admin123")
        db.session.add(admin)
        db.session.commit()

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'business_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'business_id' not in session:
            return redirect(url_for('login'))
        business = Business.query.get(session['business_id'])
        if not business or not business.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        slug = request.form.get('slug', '').strip().lower()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not name or not slug or not email or not password:
            flash('All fields are required.')
            return redirect(url_for('signup'))

        if Business.query.filter_by(slug=slug).first():
            flash('That URL is already taken.')
            return redirect(url_for('signup'))

        if Business.query.filter_by(email=email).first():
            flash('Email already registered.')
            return redirect(url_for('signup'))

        # Basic slug validation
        if not slug.replace('-', '').replace('_', '').isalnum():
            flash('URL can only contain letters, numbers, hyphens and underscores.')
            return redirect(url_for('signup'))

        business = Business(name=name, slug=slug, email=email)
        business.set_password(password)
        db.session.add(business)
        db.session.commit()

        session['business_id'] = business.id
        return redirect(url_for('business_dashboard', slug=slug))

    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        business = Business.query.filter_by(email=email).first()
        if business and business.check_password(password):
            session['business_id'] = business.id
            if business.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('business_dashboard', slug=business.slug))
        flash('Invalid email or password.')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('business_id', None)
    return redirect(url_for('home'))

@app.route('/<slug>')
def customer_page(slug):
    # Prevent reserved paths from being treated as business slugs
    reserved = ['signup', 'login', 'logout', 'admin', 'dashboard', 'static']
    if slug in reserved:
        abort(404)
    business = Business.query.filter_by(slug=slug).first_or_404()
    return render_template('customer.html', business=business)

@app.route('/<slug>/submit', methods=['POST'])
def submit(slug):
    business = Business.query.filter_by(slug=slug).first_or_404()
    rating = int(request.form.get('rating', 0))
    comment = request.form.get('comment', '')
    name = request.form.get('name', '')
    email = request.form.get('email', '')
    phone = request.form.get('phone', '')
    marketing_permission = request.form.get('marketing_permission') == 'on'

    photo_filename = None
    if 'photo' in request.files:
        file = request.files['photo']
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{file.filename}")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            photo_filename = filename

    feedback = Feedback(
        business_id=business.id,
        rating=rating,
        comment=comment,
        customer_name=name,
        customer_email=email,
        customer_phone=phone,
        marketing_permission=marketing_permission,
        photo_filename=photo_filename
    )
    db.session.add(feedback)
    db.session.commit()

    return render_template('thankyou.html', business=business, rating=rating)

@app.route('/dashboard')
@login_required
def dashboard_redirect():
    business = Business.query.get(session['business_id'])
    if business.is_admin:
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('business_dashboard', slug=business.slug))

@app.route('/dashboard/<slug>')
@login_required
def business_dashboard(slug):
    business = Business.query.filter_by(slug=slug).first_or_404()
    current = Business.query.get(session['business_id'])
    if not current.is_admin and current.id != business.id:
        abort(403)

    feedbacks = Feedback.query.filter_by(business_id=business.id).order_by(Feedback.created_at.desc()).all()
    
    total = len(feedbacks)
    avg_rating = round(sum(f.rating for f in feedbacks) / total, 1) if total else 0
    high_ratings = sum(1 for f in feedbacks if f.rating >= 4)
    low_ratings = sum(1 for f in feedbacks if f.rating <= 3)
    with_permission = sum(1 for f in feedbacks if f.marketing_permission)
    open_issues = sum(1 for f in feedbacks if f.status in ['new', 'in_progress'] and f.rating <= 3)
    resolved_count = sum(1 for f in feedbacks if f.status in ['resolved', 'closed'])
    platforms = business.get_platforms()
    
    return render_template('business_dashboard.html', 
                         business=business, 
                         feedbacks=feedbacks,
                         total=total,
                         avg_rating=avg_rating,
                         high_ratings=high_ratings,
                         low_ratings=low_ratings,
                         with_permission=with_permission,
                         open_issues=open_issues,
                         resolved_count=resolved_count,
                         platforms=platforms,
                         current_user=current)

@app.route('/admin')
@admin_required
def admin_dashboard():
    businesses = Business.query.filter_by(is_admin=False).order_by(Business.created_at.desc()).all()
    total_businesses = len(businesses)
    total_feedback = Feedback.query.count()
    return render_template('admin.html', businesses=businesses, total_businesses=total_businesses, total_feedback=total_feedback)

@app.route('/dashboard/<slug>/settings', methods=['GET', 'POST'])
@login_required
def business_settings(slug):
    business = Business.query.filter_by(slug=slug).first_or_404()
    current = Business.query.get(session['business_id'])
    if not current.is_admin and current.id != business.id:
        abort(403)

    if request.method == 'POST':
        business.name = request.form.get('name', business.name)
        business.accent_color = request.form.get('accent_color', business.accent_color)
        business.logo_url = request.form.get('logo_url', '') or None
        
        platforms = {}
        platform_names = request.form.getlist('platform_name')
        platform_urls = request.form.getlist('platform_url')
        for name, url in zip(platform_names, platform_urls):
            name = name.strip().lower()
            url = url.strip()
            if name and url:
                platforms[name] = url
        business.set_platforms(platforms)
        
        db.session.commit()
        return redirect(url_for('business_dashboard', slug=slug))
    
    platforms = business.get_platforms()
    return render_template('settings.html', business=business, platforms=platforms)

@app.route('/update_status/<int:feedback_id>', methods=['POST'])
@login_required
def update_status(feedback_id):
    feedback = Feedback.query.get_or_404(feedback_id)
    current = Business.query.get(session['business_id'])
    if not current.is_admin and current.id != feedback.business_id:
        abort(403)

    new_status = request.form.get('status', 'new')
    feedback.status = new_status
    feedback.internal_notes = request.form.get('notes', feedback.internal_notes)
    feedback.resolution_action = request.form.get('resolution_action', feedback.resolution_action)
    if new_status in ['resolved', 'closed'] and not feedback.resolved_at:
        feedback.resolved_at = datetime.utcnow()
    elif new_status not in ['resolved', 'closed']:
        feedback.resolved_at = None
    db.session.commit()
    return redirect(request.referrer or url_for('dashboard'))

@app.route('/request_public/<int:feedback_id>', methods=['POST'])
@login_required
def request_public(feedback_id):
    feedback = Feedback.query.get_or_404(feedback_id)
    current = Business.query.get(session['business_id'])
    if not current.is_admin and current.id != feedback.business_id:
        abort(403)
    feedback.public_requested = True
    db.session.commit()
    return redirect(request.referrer or url_for('dashboard'))

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)
