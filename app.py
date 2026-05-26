"""
Zero Hunger Platform — Full-featured Flask application
Features: Username/password login, donor/receiver roles, location-based matching,
          admin dashboard, donation & request management
"""

import os, random, string, threading, schedule, time
from datetime import datetime, timedelta
from math import radians, cos, sin, asin, sqrt
from functools import wraps

from flask import (Flask, render_template, request, redirect,
                   url_for, flash, session, jsonify, abort)
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()

# ─── App Setup ────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'zerohunger_dev_secret')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///zerohunger.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=8)

# Mail config
app.config['MAIL_SERVER']   = 'smtp.gmail.com'
app.config['MAIL_PORT']     = 587
app.config['MAIL_USE_TLS']  = True
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = ('Zero Hunger Platform', os.getenv('MAIL_USERNAME', ''))

db   = SQLAlchemy(app)
mail = Mail(app)

# ─── Models ───────────────────────────────────────────────────────────────────

class User(db.Model):
    __tablename__ = 'users'
    id           = db.Column(db.Integer, primary_key=True)
    name         = db.Column(db.String(100), nullable=False)
    email        = db.Column(db.String(120), nullable=False, unique=True)
    password_hash= db.Column(db.String(256), nullable=False)
    role         = db.Column(db.String(20), nullable=False)   # donor | receiver | admin
    phone        = db.Column(db.String(20))
    organization = db.Column(db.String(150))
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    # OTP fields
    otp          = db.Column(db.String(6))
    otp_expiry   = db.Column(db.DateTime)

    donations    = db.relationship('FoodDonation', backref='donor_user', lazy=True,
                                   foreign_keys='FoodDonation.donor_id')
    requests     = db.relationship('FoodRequest',  backref='receiver_user', lazy=True,
                                   foreign_keys='FoodRequest.receiver_id')

    def set_password(self, pw): self.password_hash = generate_password_hash(pw)
    def check_password(self, pw): return check_password_hash(self.password_hash, pw)

    def generate_otp(self):
        self.otp = ''.join(random.choices(string.digits, k=6))
        self.otp_expiry = datetime.utcnow() + timedelta(minutes=10)
        return self.otp

    def verify_otp(self, code):
        if self.otp == code and self.otp_expiry and datetime.utcnow() < self.otp_expiry:
            self.otp = None
            self.otp_expiry = None
            return True
        return False


class FoodDonation(db.Model):
    __tablename__ = 'food_donations'
    id              = db.Column(db.Integer, primary_key=True)
    donor_id        = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    source_name     = db.Column(db.String(150), nullable=False)   # hotel/org name
    source_type     = db.Column(db.String(50),  nullable=False)   # hotel/ngo/individual/other
    food_items      = db.Column(db.String(200),  nullable=False)
    quantity        = db.Column(db.String(80),   nullable=False)
    unit            = db.Column(db.String(30),   default='servings')
    expiry_datetime = db.Column(db.DateTime,     nullable=False)
    prep_datetime   = db.Column(db.DateTime,     nullable=False)
    contact_name    = db.Column(db.String(100),  nullable=False)
    contact_phone   = db.Column(db.String(20),   nullable=False)
    contact_email   = db.Column(db.String(120))
    address         = db.Column(db.String(250),  nullable=False)
    latitude        = db.Column(db.Float,        default=13.0827)
    longitude       = db.Column(db.Float,        default=80.2707)
    notes           = db.Column(db.Text)
    status          = db.Column(db.String(20),   default='available')  # available|claimed|expired
    created_at      = db.Column(db.DateTime,     default=datetime.utcnow)


class FoodRequest(db.Model):
    __tablename__ = 'food_requests'
    id              = db.Column(db.Integer, primary_key=True)
    receiver_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    requester_name  = db.Column(db.String(150), nullable=False)
    organization    = db.Column(db.String(150))
    food_needed     = db.Column(db.String(200),  nullable=False)
    quantity        = db.Column(db.String(80),   nullable=False)
    unit            = db.Column(db.String(30),   default='servings')
    needed_by       = db.Column(db.DateTime,     nullable=False)
    contact_name    = db.Column(db.String(100),  nullable=False)
    contact_phone   = db.Column(db.String(20),   nullable=False)
    contact_email   = db.Column(db.String(120))
    address         = db.Column(db.String(250),  nullable=False)
    latitude        = db.Column(db.Float,        default=13.0827)
    longitude       = db.Column(db.Float,        default=80.2707)
    notes           = db.Column(db.Text)
    status          = db.Column(db.String(20),   default='open')  # open|fulfilled|closed
    created_at      = db.Column(db.DateTime,     default=datetime.utcnow)

class DonationClaimRequest(db.Model):
    """Tracks a receiver's request to claim a specific donation."""
    __tablename__ = 'donation_claim_requests'
    id           = db.Column(db.Integer, primary_key=True)
    donation_id  = db.Column(db.Integer, db.ForeignKey('food_donations.id'), nullable=False)
    receiver_id  = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    message      = db.Column(db.String(300))
    status       = db.Column(db.String(20), default='pending')  # pending|accepted|rejected
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    donation = db.relationship('FoodDonation', backref='claim_requests')
    receiver = db.relationship('User', backref='claim_requests')

# ─── Helpers ──────────────────────────────────────────────────────────────────

def haversine(lat1, lon1, lat2, lon2):
    """Return distance in km between two lat/lon points."""
    R = 6371
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1; dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
    return R * 2 * asin(sqrt(a))


def send_otp_email(user):
    otp = user.generate_otp()
    db.session.commit()
    try:
        msg = Message(
            subject='🔐 Your Zero Hunger Login OTP',
            recipients=[user.email],
            html=render_template('email_otp.html', user=user, otp=otp)
        )
        mail.send(msg)
        return True, otp
    except Exception as e:
        print(f"[Email Error] {e}")
        # Return OTP for dev/fallback so login still works
        return False, otp


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                flash('Please log in.', 'warning')
                return redirect(url_for('login'))
            if session.get('user_role') not in roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated
    return decorator


def current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None


app.jinja_env.globals['current_user'] = current_user
app.jinja_env.globals['now'] = datetime.utcnow

# ─── Auth Routes ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        role = session.get('user_role')
        if role == 'donor':    return redirect(url_for('donor_home'))
        if role == 'receiver': return redirect(url_for('receiver_home'))
        if role == 'admin':    return redirect(url_for('admin_dashboard'))
    stats = {
        'donations':     FoodDonation.query.count(),
        'available':     FoodDonation.query.filter_by(status='available').count(),
        'open_requests': FoodRequest.query.filter_by(status='open').count(),
        'users':         User.query.filter(User.role != 'admin').count(),
    }
    return render_template('landing.html', stats=stats)


@app.route('/api/stats')
def api_stats():
    return jsonify({
        'donations': FoodDonation.query.count(),
        'available': FoodDonation.query.filter_by(status='available').count(),
        'open_requests': FoodRequest.query.filter_by(status='open').count(),
        'users': User.query.filter(User.role != 'admin').count(),
    })


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name         = request.form['name'].strip()
        email        = request.form['email'].strip().lower()
        password     = request.form['password']
        role         = request.form['role']      # donor | receiver
        phone        = request.form.get('phone', '').strip()
        organization = request.form.get('organization', '').strip()

        if role not in ('donor', 'receiver'):
            flash('Invalid role selected.', 'error')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Email already registered. Please log in.', 'error')
            return redirect(url_for('login'))

        user = User(name=name, email=email, role=role, phone=phone, organization=organization)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f'Account created! Welcome, {name}. Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email'].strip().lower()
        password = request.form['password']

        # Admin shortcut
        if email == os.getenv('ADMIN_EMAIL') and password == os.getenv('ADMIN_PASSWORD', 'Admin@123'):
            admin = User.query.filter_by(role='admin').first()
            if not admin:
                admin = User(name='Admin', email=email, role='admin')
                admin.set_password(password)
                db.session.add(admin)
                db.session.commit()
            session['user_id']    = admin.id
            session['user_role']  = 'admin'
            session['user_name']  = admin.name
            session.permanent     = True
            flash('Welcome, Admin!', 'success')
            return redirect(url_for('admin_dashboard'))

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash('Invalid email or password.', 'error')
            return redirect(url_for('login'))

        # Direct login — no OTP step
        session['user_id']   = user.id
        session['user_role'] = user.role
        session['user_name'] = user.name
        session.permanent    = True
        flash(f'Welcome back, {user.name}!', 'success')
        if user.role == 'donor':    return redirect(url_for('donor_home'))
        if user.role == 'receiver': return redirect(url_for('receiver_home'))
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))

# ─── Donor Routes ─────────────────────────────────────────────────────────────

@app.route('/donor')
@role_required('donor')
def donor_home():
    user = current_user()
    my_donations = FoodDonation.query.filter_by(donor_id=user.id)\
                                     .order_by(FoodDonation.created_at.desc()).all()
    donation_ids = [d.id for d in my_donations]
    pending_claims = DonationClaimRequest.query\
        .filter(DonationClaimRequest.donation_id.in_(donation_ids),
                DonationClaimRequest.status == 'pending')\
        .order_by(DonationClaimRequest.created_at.desc()).all()
    return render_template('donor_home.html', user=user, my_donations=my_donations,
                           pending_claims=pending_claims)


@app.route('/donor/add', methods=['GET', 'POST'])
@role_required('donor')
def donor_add():
    user = current_user()
    if request.method == 'POST':
        try:
            expiry_dt = datetime.strptime(request.form['expiry_datetime'], '%Y-%m-%dT%H:%M')
            prep_dt   = datetime.strptime(request.form['prep_datetime'],   '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Invalid date/time format.', 'error')
            return redirect(url_for('donor_add'))

        lat = float(request.form.get('latitude') or 13.0827)
        lng = float(request.form.get('longitude') or 80.2707)

        d = FoodDonation(
            donor_id        = user.id,
            source_name     = request.form['source_name'].strip(),
            source_type     = request.form['source_type'],
            food_items      = request.form['food_items'].strip(),
            quantity        = request.form['quantity'].strip(),
            unit            = request.form.get('unit', 'servings'),
            expiry_datetime = expiry_dt,
            prep_datetime   = prep_dt,
            contact_name    = request.form['contact_name'].strip(),
            contact_phone   = request.form['contact_phone'].strip(),
            contact_email   = request.form.get('contact_email', '').strip(),
            address         = request.form['address'].strip(),
            latitude        = lat,
            longitude       = lng,
            notes           = request.form.get('notes', '').strip()
        )
        db.session.add(d)
        db.session.commit()
        flash('Donation listed successfully! Receivers can now see it.', 'success')
        return redirect(url_for('donor_home'))
    return render_template('donor_add.html', user=user)


@app.route('/donor/delete/<int:did>', methods=['POST'])
@role_required('donor')
def donor_delete(did):
    user = current_user()
    d = FoodDonation.query.get_or_404(did)
    if d.donor_id != user.id:
        abort(403)
    db.session.delete(d)
    db.session.commit()
    flash('Donation removed.', 'success')
    return redirect(url_for('donor_home'))


@app.route('/donor/requests')
@role_required('donor')
def donor_view_requests():
    """Donor sees all receiver food requests so they can contact receivers."""
    user  = current_user()
    status_filter = request.args.get('status', '')
    food_filter   = request.args.get('food', '').strip().lower()
    lat_str = request.args.get('lat', '')
    lng_str = request.args.get('lng', '')
    radius  = float(request.args.get('radius', 20))

    query = FoodRequest.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    all_reqs = query.order_by(FoodRequest.created_at.desc()).all()

    # Text filter
    if food_filter:
        all_reqs = [r for r in all_reqs if food_filter in r.food_needed.lower()]

    # Distance calculation & optional geo filter
    user_lat = float(lat_str) if lat_str else None
    user_lng = float(lng_str) if lng_str else None
    result = []
    for r in all_reqs:
        dist = None
        if user_lat and user_lng:
            dist = round(haversine(user_lat, user_lng, r.latitude, r.longitude), 1)
            if dist > radius:
                continue
        result.append({'req': r, 'distance': dist})

    return render_template('donor_view_requests.html', user=user, items=result,
                           status_filter=status_filter, food_filter=food_filter,
                           user_lat=user_lat, user_lng=user_lng, radius=radius)

# ─── Receiver Routes ──────────────────────────────────────────────────────────

@app.route('/receiver')
@role_required('receiver')
def receiver_home():
    user = current_user()
    my_requests = FoodRequest.query.filter_by(receiver_id=user.id)\
                                   .order_by(FoodRequest.created_at.desc()).all()
    fulfilled_claims = DonationClaimRequest.query.filter_by(
        receiver_id=user.id, status='accepted').count()
    pending_sent = DonationClaimRequest.query.filter_by(
        receiver_id=user.id, status='pending').count()
    return render_template('receiver_home.html', user=user, my_requests=my_requests,
                           fulfilled_claims=fulfilled_claims, pending_sent=pending_sent)


@app.route('/receiver/add', methods=['GET', 'POST'])
@role_required('receiver')
def receiver_add():
    user = current_user()
    if request.method == 'POST':
        try:
            needed_by = datetime.strptime(request.form['needed_by'], '%Y-%m-%dT%H:%M')
        except ValueError:
            flash('Invalid date/time format.', 'error')
            return redirect(url_for('receiver_add'))

        lat = float(request.form.get('latitude') or 13.0827)
        lng = float(request.form.get('longitude') or 80.2707)

        r = FoodRequest(
            receiver_id    = user.id,
            requester_name = request.form['requester_name'].strip(),
            organization   = request.form.get('organization', '').strip(),
            food_needed    = request.form['food_needed'].strip(),
            quantity       = request.form['quantity'].strip(),
            unit           = request.form.get('unit', 'servings'),
            needed_by      = needed_by,
            contact_name   = request.form['contact_name'].strip(),
            contact_phone  = request.form['contact_phone'].strip(),
            contact_email  = request.form.get('contact_email', '').strip(),
            address        = request.form['address'].strip(),
            latitude       = lat,
            longitude      = lng,
            notes          = request.form.get('notes', '').strip()
        )
        db.session.add(r)
        db.session.commit()
        flash('Food request posted! Donors can now see it.', 'success')
        return redirect(url_for('receiver_home'))
    return render_template('receiver_add.html', user=user)


@app.route('/receiver/delete/<int:rid>', methods=['POST'])
@role_required('receiver')
def receiver_delete(rid):
    user = current_user()
    r = FoodRequest.query.get_or_404(rid)
    if r.receiver_id != user.id:
        abort(403)
    db.session.delete(r)
    db.session.commit()
    flash('Food request removed.', 'success')
    return redirect(url_for('receiver_home'))


@app.route('/receiver/request-donation/<int:did>', methods=['POST'])
@role_required('receiver')
def receiver_request_donation(did):
    """Receiver sends a claim request for a specific donation."""
    user = current_user()
    donation = FoodDonation.query.get_or_404(did)

    if donation.status != 'available':
        flash('This donation is no longer available.', 'error')
        return redirect(url_for('receiver_view_donations'))

    # Prevent duplicate pending requests
    existing = DonationClaimRequest.query.filter_by(
        donation_id=did, receiver_id=user.id, status='pending').first()
    if existing:
        flash('You have already sent a request for this donation.', 'warning')
        return redirect(url_for('receiver_view_donations'))

    message = request.form.get('message', '').strip()
    claim = DonationClaimRequest(
        donation_id=did,
        receiver_id=user.id,
        message=message
    )
    db.session.add(claim)
    db.session.commit()
    flash('Request sent to the donor! You will be notified when they accept.', 'success')
    return redirect(url_for('receiver_view_donations'))


@app.route('/donor/accept-claim/<int:claim_id>', methods=['POST'])
@role_required('donor')
def donor_accept_claim(claim_id):
    """Donor accepts a receiver's claim request."""
    user = current_user()
    claim = DonationClaimRequest.query.get_or_404(claim_id)
    donation = claim.donation

    # Only the donor who owns this donation can accept
    if donation.donor_id != user.id:
        abort(403)

    if claim.status != 'pending':
        flash('This request has already been processed.', 'warning')
        return redirect(url_for('donor_home'))

    # Accept this claim
    claim.status = 'accepted'
    donation.status = 'claimed'

    # Reject all other pending claims for the same donation
    other_claims = DonationClaimRequest.query.filter(
        DonationClaimRequest.donation_id == donation.id,
        DonationClaimRequest.id != claim_id,
        DonationClaimRequest.status == 'pending'
    ).all()
    for c in other_claims:
        c.status = 'rejected'

    db.session.commit()
    flash(f'Accepted! Donation marked as claimed for {claim.receiver.name}.', 'success')
    return redirect(url_for('donor_home'))


@app.route('/receiver/donations')
@role_required('receiver')
def receiver_view_donations():
    """Receiver sees all donor donations so they can contact donors."""
    user = current_user()
    status_filter = request.args.get('status', 'available')
    source_filter = request.args.get('source', '')
    food_filter   = request.args.get('food', '').strip().lower()
    lat_str = request.args.get('lat', '')
    lng_str = request.args.get('lng', '')
    radius  = float(request.args.get('radius', 20))

    query = FoodDonation.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    if source_filter:
        query = query.filter_by(source_type=source_filter)
    all_donations = query.order_by(FoodDonation.created_at.desc()).all()

    if food_filter:
        all_donations = [d for d in all_donations if food_filter in d.food_items.lower()]

    user_lat = float(lat_str) if lat_str else None
    user_lng = float(lng_str) if lng_str else None
    result = []
    for d in all_donations:
        dist = None
        if user_lat and user_lng:
            dist = round(haversine(user_lat, user_lng, d.latitude, d.longitude), 1)
            if dist > radius:
                continue
        result.append({'donation': d, 'distance': dist})

    # Sort by distance if geo filter active
    if user_lat:
        result.sort(key=lambda x: x['distance'] if x['distance'] is not None else 9999)

    # IDs of donations this receiver already has a pending/accepted request for
    my_claim_donation_ids = {
        c.donation_id for c in DonationClaimRequest.query.filter_by(receiver_id=user.id).all()
    }

    return render_template('receiver_view_donations.html', user=user, items=result,
                           status_filter=status_filter, source_filter=source_filter,
                           food_filter=food_filter, user_lat=user_lat,
                           user_lng=user_lng, radius=radius,
                           my_claim_donation_ids=my_claim_donation_ids)

# ─── Admin Routes ─────────────────────────────────────────────────────────────

@app.route('/admin')
@role_required('admin')
def admin_dashboard():
    donors     = User.query.filter_by(role='donor').all()
    receivers  = User.query.filter_by(role='receiver').all()
    donations  = FoodDonation.query.order_by(FoodDonation.created_at.desc()).all()
    requests   = FoodRequest.query.order_by(FoodRequest.created_at.desc()).all()
    stats = {
        'donors':     len(donors),
        'receivers':  len(receivers),
        'donations':  len(donations),
        'available':  sum(1 for d in donations if d.status == 'available'),
        'requests':   len(requests),
        'open_reqs':  sum(1 for r in requests if r.status == 'open'),
    }
    return render_template('admin.html', donors=donors, receivers=receivers,
                           donations=donations, requests=requests, stats=stats)


@app.route('/admin/delete-user/<int:uid>', methods=['POST'])
@role_required('admin')
def admin_delete_user(uid):
    user = User.query.get_or_404(uid)
    if user.role == 'admin':
        flash("Cannot delete admin.", 'error')
    else:
        db.session.delete(user)
        db.session.commit()
        flash(f'User {user.name} deleted.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete-donation/<int:did>', methods=['POST'])
@role_required('admin')
def admin_delete_donation(did):
    d = FoodDonation.query.get_or_404(did)
    db.session.delete(d)
    db.session.commit()
    flash('Donation removed.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/delete-request/<int:rid>', methods=['POST'])
@role_required('admin')
def admin_delete_request(rid):
    r = FoodRequest.query.get_or_404(rid)
    db.session.delete(r)
    db.session.commit()
    flash('Request removed.', 'success')
    return redirect(url_for('admin_dashboard'))

# ─── API ──────────────────────────────────────────────────────────────────────

@app.route('/api/nearby-donations')
@login_required
def api_nearby_donations():
    lat = float(request.args.get('lat', 13.0827))
    lng = float(request.args.get('lng', 80.2707))
    radius = float(request.args.get('radius', 20))
    donations = FoodDonation.query.filter_by(status='available').all()
    result = []
    for d in donations:
        dist = haversine(lat, lng, d.latitude, d.longitude)
        if dist <= radius:
            result.append({
                'id': d.id, 'food_items': d.food_items, 'quantity': d.quantity,
                'address': d.address, 'lat': d.latitude, 'lng': d.longitude,
                'distance': round(dist, 1),
                'contact_phone': d.contact_phone, 'contact_name': d.contact_name,
                'source_name': d.source_name, 'expiry': d.expiry_datetime.strftime('%d %b %H:%M')
            })
    result.sort(key=lambda x: x['distance'])
    return jsonify(result)


@app.route('/api/nearby-requests')
@login_required
def api_nearby_requests():
    lat = float(request.args.get('lat', 13.0827))
    lng = float(request.args.get('lng', 80.2707))
    radius = float(request.args.get('radius', 20))
    reqs = FoodRequest.query.filter_by(status='open').all()
    result = []
    for r in reqs:
        dist = haversine(lat, lng, r.latitude, r.longitude)
        if dist <= radius:
            result.append({
                'id': r.id, 'food_needed': r.food_needed, 'quantity': r.quantity,
                'address': r.address, 'lat': r.latitude, 'lng': r.longitude,
                'distance': round(dist, 1),
                'contact_phone': r.contact_phone, 'contact_name': r.contact_name,
                'requester_name': r.requester_name,
                'needed_by': r.needed_by.strftime('%d %b %H:%M')
            })
    result.sort(key=lambda x: x['distance'])
    return jsonify(result)

# ─── Error Handlers ───────────────────────────────────────────────────────────

@app.errorhandler(403)
def forbidden(e):
    return render_template('403.html'), 403

# ─── Scheduler ────────────────────────────────────────────────────────────────

def check_expiry():
    with app.app_context():
        now = datetime.utcnow()
        expired = FoodDonation.query.filter(
            FoodDonation.expiry_datetime <= now,
            FoodDonation.status == 'available'
        ).all()
        for d in expired:
            d.status = 'expired'
        if expired:
            db.session.commit()
            print(f"[Scheduler] Marked {len(expired)} donations as expired.")


def run_scheduler():
    schedule.every(30).minutes.do(check_expiry)
    while True:
        schedule.run_pending()
        time.sleep(60)

# ─── Main ─────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        # Ensure admin exists
        admin_email = os.getenv('ADMIN_EMAIL', 'admin@zerohunger.com')
        if not User.query.filter_by(role='admin').first():
            admin = User(name='Admin', email=admin_email, role='admin')
            admin.set_password(os.getenv('ADMIN_PASSWORD', 'Admin@123'))
            db.session.add(admin)
            db.session.commit()
            print(f"[Setup] Admin created: {admin_email}")
    threading.Thread(target=run_scheduler, daemon=True).start()
    app.run(debug=True, port=5000)
