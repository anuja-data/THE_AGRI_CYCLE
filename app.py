import os, re, math, secrets
from datetime import datetime
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import mysql.connector
from mysql.connector import Error
import cloudinary
import cloudinary.uploader

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)
app.config.update(
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    UPLOAD_FOLDER=str(Path(app.root_path) / 'static' / 'uploads'),
)
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
cloudinary.config(
    cloud_name=os.getenv('CLOUDINARY_CLOUD_NAME'),
    api_key=os.getenv('CLOUDINARY_API_KEY'),
    api_secret=os.getenv('CLOUDINARY_API_SECRET'),
    secure=True,
)


def get_db():
    required = ['DB_HOST', 'DB_USER', 'DB_PASSWORD', 'DB_NAME']
    missing = [k for k in required if os.getenv(k) is None]
    if missing:
        raise RuntimeError('Missing database settings in .env: ' + ', '.join(missing))
    return mysql.connector.connect(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', '3306')),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        database=os.getenv('DB_NAME'),
        connection_timeout=15,
        autocommit=False,
    )


def query(sql, params=(), one=False, commit=False):
    conn = get_db(); cur = conn.cursor(dictionary=True)
    try:
        cur.execute(sql, params)
        if cur.with_rows:
            result = cur.fetchone() if one else cur.fetchall()
        else:
            result = None
        if commit: conn.commit()
        return result
    except Exception:
        if commit: conn.rollback()
        raise
    finally:
        cur.close(); conn.close()


def current_user():
    if not session.get('user_id'): return None
    role = session.get('role')
    table, key = {'Farmer': ('farmers','farmer_id'), 'Buyer': ('buyers','buyer_id'), 'Admin': ('admins','admin_id')}.get(role, (None,None))
    if not table: return None
    try: return query(f'SELECT * FROM {table} WHERE {key}=%s', (session['user_id'],), one=True)
    except Error: app.logger.exception('Could not load current user'); return None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'): return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if session.get('role') not in roles: abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def user_table(role):
    return ('farmers','farmer_id') if role == 'Farmer' else ('buyers','buyer_id')


def haversine(lat1, lon1, lat2, lon2):
    radius=6371; rad=math.pi/180
    dlat=(float(lat2)-float(lat1))*rad; dlon=(float(lon2)-float(lon1))*rad
    a=math.sin(dlat/2)**2 + math.cos(float(lat1)*rad)*math.cos(float(lat2)*rad)*math.sin(dlon/2)**2
    return 2*radius*math.asin(math.sqrt(a))


def listings_for_buyer(filters=None):
    filters=filters or {}
    sql="""SELECT w.*, f.full_name farmer_name, f.phone farmer_phone, f.location farmer_location
           FROM waste_listings w JOIN farmers f ON f.farmer_id=w.farmer_id
           WHERE w.status='Active' AND COALESCE(f.account_status,'Active')='Active'"""
    args=[]
    search=(filters.get('search') or '').strip(); category=(filters.get('category') or '').strip()
    location=(filters.get('location') or '').strip(); sort=filters.get('sort','newest')
    if search:
        sql += ' AND (w.waste_type LIKE %s OR w.location LIKE %s)'; args += [f'%{search}%', f'%{search}%']
    if category: sql += ' AND w.category=%s'; args.append(category)
    if location: sql += ' AND w.location LIKE %s'; args.append(f'%{location}%')
    sql += ' ORDER BY w.price ASC' if sort=='price_low' else ' ORDER BY w.price DESC' if sort=='price_high' else ' ORDER BY w.created_at DESC'
    rows=query(sql,args)
    lat=session.get('gps_lat'); lon=session.get('gps_lon')
    for row in rows:
        row['distance_km'] = round(haversine(lat,lon,row['latitude'],row['longitude']),1) if lat is not None and lon is not None and row.get('latitude') is not None and row.get('longitude') is not None else None
    return rows


def image_url(value):
    if not value: return None
    value=str(value)
    if value.startswith(('https://','http://')): return value
    return url_for('static', filename='uploads/'+value)


@app.context_processor
def inject_globals():
    return {'logged_user': current_user(), 'logged_role': session.get('role'), 'image_url': image_url}


@app.route('/')
def index():
    return redirect(url_for('dashboard') if session.get('user_id') else url_for('login'))


@app.route('/register', methods=['GET','POST'])
def register():
    if request.method=='POST':
        role=request.form.get('role',''); name=request.form.get('full_name','').strip()
        email=request.form.get('email','').strip().lower(); phone=request.form.get('phone','').strip()
        location=request.form.get('location','').strip(); pw=request.form.get('password',''); confirm=request.form.get('confirm_password','')
        error=None
        if role not in ('Farmer','Buyer'): error='Choose Farmer or Buyer. Admin accounts are created by the project administrator.'
        elif not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,98}",name): error='Enter a valid full name (2–99 characters).'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email): error='Enter a valid email address.'
        elif not re.fullmatch(r'\d{10}',phone): error='Phone number must contain exactly 10 digits.'
        elif not 3 <= len(location) <= 150: error='Enter a valid city or address (3–150 characters).'
        elif len(pw)<8 or not re.search(r'[A-Za-z]',pw) or not re.search(r'\d',pw): error='Password must be at least 8 characters and include a letter and a number.'
        elif pw != confirm: error='Passwords do not match.'
        if error: flash(error,'error')
        else:
            table,key=user_table(role); conn=get_db(); cur=conn.cursor()
            try:
                cur.execute(f'SELECT {key} FROM {table} WHERE email=%s',(email,))
                if cur.fetchone(): flash('This email is already registered.','error')
                else:
                    cur.execute(f'INSERT INTO {table} (full_name,email,phone,password,location) VALUES (%s,%s,%s,%s,%s)',(name,email,phone,generate_password_hash(pw),location))
                    conn.commit(); flash('Account created. Please sign in.','success'); return redirect(url_for('login'))
            except Error:
                conn.rollback(); app.logger.exception('Registration failed'); flash('Could not create account. Please check the database connection.','error')
            finally: cur.close(); conn.close()
    return render_template('auth.html',mode='register')


@app.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        role=request.form.get('role',''); email=request.form.get('email','').strip().lower(); pw=request.form.get('password','')
        mapping={'Farmer':('farmers','farmer_id'),'Buyer':('buyers','buyer_id'),'Admin':('admins','admin_id')}
        if role not in mapping: flash('Select your account type.','error')
        elif not email or not pw: flash('Enter your email and password.','error')
        else:
            table,key=mapping[role]
            try: user=query(f'SELECT * FROM {table} WHERE email=%s',(email,),one=True)
            except Error: app.logger.exception('Login database error'); user=None
            valid=False
            if user and user.get('account_status','Active') != 'Suspended':
                stored=user.get('password','')
                try: valid=check_password_hash(stored,pw)
                except (ValueError,TypeError): valid=False
                if not valid and stored==pw: valid=True
                if valid and stored==pw:
                    query(f'UPDATE {table} SET password=%s WHERE {key}=%s',(generate_password_hash(pw),user[key]),commit=True)
            if valid:
                session.clear(); session.update(user_id=user[key],role=role); return redirect(url_for('dashboard'))
            flash('Invalid email, password or account type.','error')
    return render_template('auth.html',mode='login')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear(); flash('You have signed out.','success'); return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    role=session['role']; user=current_user()
    if not user: session.clear(); return redirect(url_for('login'))
    if role=='Buyer':
        products=listings_for_buyer(); nearby=nearby_products(products,user)
        req=query('SELECT COUNT(*) n FROM waste_requests WHERE buyer_id=%s',(user['buyer_id'],),one=True)['n']
        orders_count=query('SELECT COUNT(*) n FROM buyer_orders WHERE buyer_id=%s',(user['buyer_id'],),one=True)['n']
        return render_template('buyer_dashboard.html',user=user,products=products[:6],available=len(products),nearby=len(nearby),requests=req,orders=orders_count)
    if role=='Farmer':
        fid=user['farmer_id']; stats={}
        stats['total_waste']=query('SELECT COALESCE(SUM(quantity),0) n FROM waste_listings WHERE farmer_id=%s',(fid,),one=True)['n']
        stats['available_waste']=query("SELECT COALESCE(SUM(quantity),0) n FROM waste_listings WHERE farmer_id=%s AND status='Active'",(fid,),one=True)['n']
        stats['pending_requests']=query("SELECT COUNT(*) n FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id WHERE w.farmer_id=%s AND r.status='Pending'",(fid,),one=True)['n']
        stats['completed_orders']=query("SELECT COUNT(*) n FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id WHERE w.farmer_id=%s AND r.status='Completed'",(fid,),one=True)['n']
        activities=query('SELECT * FROM waste_listings WHERE farmer_id=%s ORDER BY created_at DESC LIMIT 5',(fid,))
        return render_template('farmer_dashboard.html',user=user,stats=stats,activities=activities)
    stats={k:query(v,one=True)['n'] for k,v in {'users':'SELECT (SELECT COUNT(*) FROM farmers)+(SELECT COUNT(*) FROM buyers) n','farmers':'SELECT COUNT(*) n FROM farmers','buyers':'SELECT COUNT(*) n FROM buyers','listings':'SELECT COUNT(*) n FROM waste_listings','requests':'SELECT COUNT(*) n FROM waste_requests'}.items()}
    users=query("SELECT full_name,email,location,account_status status,'Farmer' role,farmer_id user_id FROM farmers UNION ALL SELECT full_name,email,location,account_status status,'Buyer' role,buyer_id user_id FROM buyers ORDER BY full_name")
    tab=request.args.get('tab','users')
    listings=query('SELECT w.*,f.full_name farmer_name FROM waste_listings w JOIN farmers f ON f.farmer_id=w.farmer_id ORDER BY w.created_at DESC LIMIT 100') if tab=='listings' else []
    reqs=query('SELECT r.*,w.waste_type,b.full_name buyer_name,f.full_name farmer_name FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id JOIN farmers f ON f.farmer_id=w.farmer_id LEFT JOIN buyers b ON b.buyer_id=r.buyer_id ORDER BY r.request_date DESC LIMIT 100') if tab=='requests' else []
    categories=query("SELECT category,COUNT(*) total FROM waste_listings GROUP BY category ORDER BY category") if tab=='categories' else []
    return render_template('admin.html',stats=stats,users=users,tab=tab,listings=listings,reqs=reqs,categories=categories)


def nearby_products(products,user):
    loc=(user.get('location') or '').strip().lower()
    result=[]
    for p in products:
        if p.get('distance_km') is not None:
            if p['distance_km'] <= 25: result.append(p)
        elif loc and (loc in (p.get('location') or '').lower() or (p.get('location') or '').lower() in loc):
            p['distance_km']=None; result.append(p)
    return result


@app.route('/marketplace')
@roles_required('Buyer')
def marketplace():
    filters={k:request.args.get(k,'') for k in ('search','category','location','sort')}
    products=listings_for_buyer(filters)
    categories=query("SELECT DISTINCT category FROM waste_listings WHERE category IS NOT NULL AND category<>'' ORDER BY category")
    return render_template('marketplace.html',products=products,filters=filters,categories=categories)


@app.route('/nearby-waste')
@roles_required('Buyer')
def nearby_waste():
    user=current_user()
    if session.get('gps_lat') is None and user.get('latitude') is not None and user.get('longitude') is not None:
        session['gps_lat']=float(user['latitude']); session['gps_lon']=float(user['longitude'])
    products=nearby_products(listings_for_buyer(),user)
    return render_template('nearby.html',products=products,location=user.get('location',''))


@app.route('/api/location',methods=['POST'])
@roles_required('Buyer')
def save_location():
    data=request.get_json(silent=True) or {}
    try:
        lat=float(data['latitude']); lon=float(data['longitude'])
        if not (-90<=lat<=90 and -180<=lon<=180): raise ValueError()
    except (KeyError,ValueError,TypeError): return jsonify(ok=False,message='Invalid coordinates'),400
    session['gps_lat']=lat; session['gps_lon']=lon
    try: query('UPDATE buyers SET latitude=%s,longitude=%s WHERE buyer_id=%s',(lat,lon,session['user_id']),commit=True)
    except Error: app.logger.exception('Could not save buyer coordinates')
    return jsonify(ok=True)


@app.route('/waste/<int:listing_id>')
@roles_required('Buyer')
def waste_details(listing_id):
    product=query("SELECT w.*,f.full_name farmer_name,f.phone farmer_phone FROM waste_listings w JOIN farmers f ON f.farmer_id=w.farmer_id WHERE w.listing_id=%s AND w.status='Active'",(listing_id,),one=True)
    if not product: abort(404)
    return render_template('details.html',product=product)


@app.route('/request/<int:listing_id>',methods=['GET','POST'])
@roles_required('Buyer')
def request_waste(listing_id):
    product=query("SELECT w.*,f.full_name farmer_name,f.phone farmer_phone FROM waste_listings w JOIN farmers f ON f.farmer_id=w.farmer_id WHERE w.listing_id=%s AND w.status='Active'",(listing_id,),one=True)
    if not product: abort(404)
    if request.method=='POST':
        try:
            qty=float(request.form.get('quantity','')); address=request.form.get('delivery_address','').strip()
            if qty<=0 or qty>float(product['quantity']): raise ValueError()
            if len(address)<3: raise ValueError()
        except (ValueError,TypeError): flash('Enter a valid quantity within the available amount and a delivery address.','error'); return redirect(url_for('request_waste',listing_id=listing_id))
        user=current_user(); conn=get_db(); cur=conn.cursor()
        try:
            cur.execute("INSERT INTO waste_requests (listing_id,buyer_id,buyer_name,requested_quantity,delivery_address,message,status) VALUES (%s,%s,%s,%s,%s,%s,'Pending')",(listing_id,user['buyer_id'],user['full_name'],qty,address,request.form.get('message','').strip()[:1000]))
            conn.commit(); flash('Request sent to the farmer.','success'); return redirect(url_for('my_requests'))
        except Error: conn.rollback(); app.logger.exception('Request failed'); flash('Could not submit request. Please try again.','error')
        finally: cur.close(); conn.close()
    return render_template('request.html',product=product)


@app.route('/my-requests')
@login_required
def my_requests():
    role=session['role']
    if role=='Buyer': rows=query('SELECT r.*,w.waste_type,w.price,w.location,f.full_name farmer_name FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id JOIN farmers f ON f.farmer_id=w.farmer_id WHERE r.buyer_id=%s ORDER BY r.request_date DESC',(session['user_id'],))
    elif role=='Farmer': rows=query('SELECT r.*,w.waste_type,w.price,b.full_name buyer_name FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id LEFT JOIN buyers b ON b.buyer_id=r.buyer_id WHERE w.farmer_id=%s ORDER BY r.request_date DESC',(session['user_id'],))
    else: rows=query('SELECT r.*,w.waste_type,w.price,b.full_name buyer_name FROM waste_requests r JOIN waste_listings w ON w.listing_id=r.listing_id LEFT JOIN buyers b ON b.buyer_id=r.buyer_id ORDER BY r.request_date DESC')
    return render_template('requests.html',rows=rows)


@app.route('/requests/<int:request_id>/<action>',methods=['POST'])
@roles_required('Farmer')
def update_request(request_id, action):
    status = {
        'accept': 'Accepted',
        'reject': 'Rejected',
        'complete': 'Completed'
    }.get(action)

    if not status:
        abort(400)

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT r.*, w.price, w.listing_id, w.quantity
            FROM waste_requests r
            JOIN waste_listings w ON w.listing_id = r.listing_id
            WHERE r.request_id = %s AND w.farmer_id = %s
        """, (request_id, session['user_id']))

        req = cur.fetchone()

        if not req:
            abort(404)

        if req['status'] != 'Pending' and action in ('accept', 'reject'):
            flash('This request has already been processed.', 'info')
            return redirect(url_for('my_requests'))

        if status == 'Accepted' and float(req['requested_quantity']) > float(req['quantity']):
            flash('Not enough quantity is currently available.', 'error')
            return redirect(url_for('my_requests'))

        cur.execute(
            'UPDATE waste_requests SET status=%s WHERE request_id=%s',
            (status, request_id)
        )

        if status == 'Accepted' and req.get('buyer_id'):
            cur.execute("""
                SELECT order_id FROM buyer_orders
                WHERE buyer_id=%s AND listing_id=%s
                AND status='processing'
            """, (req['buyer_id'], req['listing_id']))

            existing_order = cur.fetchone()

            if not existing_order:
                qty = float(req['requested_quantity'])

                cur.execute("""
                    INSERT INTO buyer_orders
                    (buyer_id, listing_id, quantity_kg, status)
                    VALUES (%s, %s, %s, 'processing')
                """, (
                    req['buyer_id'],
                    req['listing_id'],
                    qty
                ))

        if status == 'Completed':
            cur.execute("""
                UPDATE buyer_orders
                SET status='Delivered'
                WHERE buyer_id=%s AND listing_id=%s
                AND status='processing'
            """, (req['buyer_id'], req['listing_id']))

        conn.commit()
        flash('Request updated successfully.', 'success')

    except Exception:
        conn.rollback()
        raise

    finally:
        cur.close()
        conn.close()

    return redirect(url_for('my_requests'))

@app.route('/orders')
@roles_required('Buyer')
def orders():
    rows=query('SELECT o.*,w.waste_type,f.full_name farmer_name,w.price,(w.price * o.quantity_kg) as Total_Price FROM buyer_orders o JOIN waste_listings w ON w.listing_id=o.listing_id JOIN farmers f ON f.farmer_id=w.farmer_id WHERE o.buyer_id=%s ORDER BY o.created_at DESC',(session['user_id'],))
    return render_template('orders.html',rows=rows)


@app.route('/my-listings',methods=['GET','POST'])
@roles_required('Farmer')
def my_listings():
    if request.method=='POST':
        name=request.form.get('waste_type','').strip(); category=request.form.get('category','Crop residue').strip(); location=request.form.get('location','').strip()
        try:
            qty=float(request.form.get('quantity','')); price=float(request.form.get('price',''))
            if not name or len(name)>100 or len(location)<3 or len(location)>150 or qty<=0 or price<0: raise ValueError()
        except (ValueError,TypeError): flash('Enter a waste name, valid location, quantity above zero and a non-negative price.','error'); return redirect(url_for('my_listings'))
        photo=request.files.get('photo'); photo_url=None
        if not photo or not photo.filename: flash('Please choose a photo for your listing.','error'); return redirect(url_for('my_listings'))
        ext=photo.filename.rsplit('.',1)[-1].lower() if '.' in photo.filename else ''
        if ext not in ALLOWED_EXTENSIONS: flash('Use a JPG, PNG or WEBP image.','error'); return redirect(url_for('my_listings'))
        if not all(os.getenv(k) for k in ('CLOUDINARY_CLOUD_NAME','CLOUDINARY_API_KEY','CLOUDINARY_API_SECRET')):
            flash('Cloudinary is not configured. Add its three keys to your private .env file.','error'); return redirect(url_for('my_listings'))
        try:
            uploaded=cloudinary.uploader.upload(photo,folder='agricycle',resource_type='image',allowed_formats=['jpg','jpeg','png','webp'],transformation={'quality':'auto','fetch_format':'auto'})
            photo_url=uploaded['secure_url']
        except Exception:
            app.logger.exception('Cloudinary upload failed'); flash('Image upload failed. Check Cloudinary settings and try again.','error'); return redirect(url_for('my_listings'))
        lat=request.form.get('latitude') or None; lon=request.form.get('longitude') or None
        try:
            if lat is not None: lat=float(lat)
            if lon is not None: lon=float(lon)
            if (lat is None) != (lon is None): lat=lon=None
            if lat is not None and not (-90<=lat<=90 and -180<=lon<=180): lat=lon=None
        except (ValueError,TypeError): lat=lon=None
        query("INSERT INTO waste_listings (farmer_id,waste_type,category,quantity,location,price,photo,latitude,longitude,status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'Active')",(session['user_id'],name,category,qty,location,price,photo_url,lat,lon),commit=True)
        flash('Listing published successfully. Buyers can now see it.','success'); return redirect(url_for('my_listings'))
    rows=query('SELECT * FROM waste_listings WHERE farmer_id=%s ORDER BY created_at DESC',(session['user_id'],))
    return render_template('listings.html',rows=rows)

@app.route('/listing/<int:listing_id>/delete', methods=['POST'])
@roles_required('Farmer')
def delete_listing(listing_id):
    query(
        "UPDATE waste_listings SET status='Rejected' WHERE listing_id=%s AND farmer_id=%s",
        (listing_id, session['user_id']),
        commit=True
    )
    flash('Listing deleted successfully.', 'success')
    return redirect(url_for('my_listings'))

@app.route('/listing/<int:listing_id>/edit',methods=['GET','POST'])
@roles_required('Farmer')
def edit_listing(listing_id):
    row=query('SELECT * FROM waste_listings WHERE listing_id=%s AND farmer_id=%s',(listing_id,session['user_id']),one=True)
    if not row: abort(404)
    if request.method=='POST':
        try:
            qty=float(request.form['quantity']); price=float(request.form['price']); name=request.form['waste_type'].strip(); location=request.form['location'].strip()
            if qty<=0 or price<0 or not name or not location: raise ValueError()
        except (ValueError,KeyError): flash('Check the listing details and try again.','error'); return redirect(url_for('edit_listing',listing_id=listing_id))
        query('UPDATE waste_listings SET waste_type=%s,category=%s,quantity=%s,price=%s,location=%s WHERE listing_id=%s AND farmer_id=%s',(name,request.form.get('category','Crop residue'),qty,price,location,listing_id,session['user_id']),commit=True)
        flash('Listing updated.','success'); return redirect(url_for('my_listings'))
    return render_template('edit_listing.html',row=row)



    flash('Listing removed from the marketplace.','success'); return redirect(url_for('my_listings'))


@app.route('/profile',methods=['GET','POST'])
@login_required
def profile():
    user=current_user(); role=session['role']
    if role=='Admin': flash('Admin profile is managed by the project administrator.','info'); return redirect(url_for('dashboard'))
    table,key=user_table(role)
    if request.method=='POST':
        name=request.form.get('full_name','').strip(); email=request.form.get('email','').strip().lower(); phone=request.form.get('phone','').strip(); location=request.form.get('location','').strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,98}",name) or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) or not re.fullmatch(r'\d{10}',phone) or len(location)<3:
            flash('Please check your name, email, phone and address.','error')
        else:
            dup=query(f'SELECT {key} FROM {table} WHERE email=%s AND {key}<>%s',(email,session['user_id']),one=True)
            if dup: flash('Email is already in use.','error')
            else:
                query(f'UPDATE {table} SET full_name=%s,email=%s,phone=%s,location=%s WHERE {key}=%s',(name,email,phone,location,session['user_id']),commit=True)
                flash('Profile updated.','success'); return redirect(url_for('profile'))
        user=current_user()
    return render_template('profile.html',user=user)


@app.route('/admin/user/<role>/<int:user_id>/status',methods=['POST'])
@roles_required('Admin')
def admin_user_status(role,user_id):
    if role not in ('Farmer','Buyer'): abort(404)
    status=request.form.get('status','')
    if status not in ('Active','Suspended'): abort(400)
    table,key=user_table(role)
    query(f'UPDATE {table} SET account_status=%s WHERE {key}=%s',(status,user_id),commit=True)
    flash('User status updated.','success'); return redirect(url_for('dashboard',tab='users'))


@app.route('/admin/listing/<int:listing_id>/status',methods=['POST'])
@roles_required('Admin')
def admin_listing_status(listing_id):
    status=request.form.get('status','')
    if status not in ('Active','Rejected','Completed'): abort(400)
    query('UPDATE waste_listings SET status=%s WHERE listing_id=%s',(status,listing_id),commit=True)
    flash('Listing status updated.','success'); return redirect(url_for('dashboard',tab='listings'))


@app.errorhandler(403)
def forbidden(e): return render_template('message.html',title='Access denied',message='You do not have permission to view this page.'),403
@app.errorhandler(404)
def not_found(e): return render_template('message.html',title='Not found',message='The requested page or listing does not exist.'),404
@app.errorhandler(413)
def too_large(e): return render_template('message.html',title='Image too large',message='Please upload an image smaller than 5 MB.'),413

if __name__=='__main__':
    app.run(host='127.0.0.1',port=int(os.getenv('PORT','5000')),debug=os.getenv('FLASK_DEBUG','0')=='1')
