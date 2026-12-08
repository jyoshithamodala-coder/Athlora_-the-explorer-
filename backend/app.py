import os, json, uuid, base64, hmac, hashlib, datetime, re, logging, secrets, socket, html
from functools import wraps
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import requests
import pymysql
import jwt
from dotenv import load_dotenv
from pymysql.cursors import DictCursor
from flask import Flask, request, jsonify, send_from_directory, Response
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
load_dotenv(os.path.join(ROOT, '.env'), override=False)
FRONT = os.path.join(ROOT, 'frontend')
SECRET = os.getenv('JWT_SECRET', '').strip()
if not SECRET or len(SECRET) < 32:
    raise RuntimeError('Set JWT_SECRET to a random value of at least 32 characters in the project .env file or hosting environment.')

class AthloraJSONProvider(DefaultJSONProvider):
    @staticmethod
    def default(value):
        if isinstance(value, Decimal):
            return float(value)
        # PyMySQL returns MySQL TIME columns as datetime.timedelta values.
        # Serialize them as HH:MM:SS so venue opening/closing times can be
        # returned by /api/my/venues and /api/venues without HTTP 500 errors.
        if isinstance(value, datetime.timedelta):
            total_seconds = int(value.total_seconds())
            sign = '-' if total_seconds < 0 else ''
            hours, remainder = divmod(abs(total_seconds), 3600)
            minutes, seconds = divmod(remainder, 60)
            return f'{sign}{hours:02d}:{minutes:02d}:{seconds:02d}'
        if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
            return value.isoformat()
        return DefaultJSONProvider.default(value)

app = Flask(__name__, static_folder=FRONT, static_url_path='')
app.json = AthloraJSONProvider(app)
allowed_origins = [x.strip() for x in os.getenv('FRONTEND_URL', '*').split(',') if x.strip()]
CORS(app, resources={r'/api/*': {'origins': allowed_origins or ['*']}}, supports_credentials=False)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
logging.basicConfig(level=os.getenv('LOG_LEVEL', 'INFO').upper())
logger = logging.getLogger('athlora')

if os.getenv('SENTRY_DSN'):
    try:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(dsn=os.getenv('SENTRY_DSN'), integrations=[FlaskIntegration()], send_default_pii=False, traces_sample_rate=float(os.getenv('SENTRY_TRACES_SAMPLE_RATE', '0')))
    except Exception:
        logger.exception('Sentry could not be initialized; continuing without error reporting.')

# DB connection is opened per request; MySQL connection details come from environment.
def db():
    return pymysql.connect(host=os.getenv('MYSQLHOST','127.0.0.1'),port=int(os.getenv('MYSQLPORT','3306')),user=os.getenv('MYSQLUSER','root'),password=os.getenv('MYSQLPASSWORD',''),database=os.getenv('MYSQLDATABASE','athlora'),charset='utf8mb4',cursorclass=DictCursor,autocommit=False,connect_timeout=int(os.getenv('MYSQL_CONNECT_TIMEOUT','8')),read_timeout=int(os.getenv('MYSQL_READ_TIMEOUT','20')),write_timeout=int(os.getenv('MYSQL_WRITE_TIMEOUT','20')))
def query(sql,args=(),one=False,commit=False):
    c=db()
    try:
        with c.cursor() as cur:
            cur.execute(sql,args); result=cur.fetchone() if one else cur.fetchall()
            if commit: c.commit()
            return result
    except: c.rollback(); raise
    finally: c.close()
def run(sql,args=()):
    c=db()
    try:
        with c.cursor() as cur: cur.execute(sql,args); rid=cur.lastrowid
        c.commit(); return rid
    except: c.rollback(); raise
    finally: c.close()
def err(msg,code=400): return jsonify({'error':msg}),code
def clean_user(u):
    if not u:return None
    u=dict(u);u.pop('password_hash',None)
    for k in ('latitude','longitude'):
        if u.get(k) is not None:u[k]=float(u[k])
    return u
def token_for(uid): return jwt.encode({'sub':str(int(uid)),'exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=int(os.getenv('JWT_TTL_DAYS','14')))},SECRET,algorithm='HS256')
def auth_required(fn):
    @wraps(fn)
    def wrap(*a,**kw):
        h=request.headers.get('Authorization','')
        try:
            if not h.startswith('Bearer '): raise ValueError()
            uid=int(jwt.decode(h[7:],SECRET,algorithms=['HS256'])['sub'])
            guser=query('SELECT * FROM users WHERE id=%s',(uid,),one=True)
            if not guser: raise ValueError()
            request.user=clean_user(guser)
        except Exception:return err('Please log in to continue.',401)
        return fn(*a,**kw)
    return wrap

def notify(uid, title, body, kind='general'):
    try:
        run('INSERT INTO notifications(user_id,title,body,kind) VALUES(%s,%s,%s,%s)', (uid, title, body, kind))
    except Exception:
        logger.exception('Could not persist in-app notification for user %s.', uid)
    key = os.getenv('RESEND_API_KEY', '').strip()
    if not key:
        return
    try:
        recipient = query('SELECT email FROM users WHERE id=%s', (uid,), one=True)
        if recipient:
            response = requests.post(
                'https://api.resend.com/emails',
                headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
                json={
                    'from': os.getenv('EMAIL_FROM', 'Athlora <onboarding@resend.dev>'),
                    'to': [recipient['email']], 'subject': title, 'text': body
                }, timeout=10
            )
            response.raise_for_status()
    except Exception:
        logger.exception('Email notification could not be sent; in-app notification remains the primary channel.')


def as_json(v,default=None):
    if v is None:return default if default is not None else []
    if isinstance(v,(list,dict)):return v
    try:return json.loads(v)
    except:return default if default is not None else []
def dt(v):
    if not v:raise ValueError('Date/time is required.')
    value=datetime.datetime.fromisoformat(str(v).replace('Z','+00:00'))
    if value.tzinfo:value=value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return value

def mysql_time(value):
    """Normalize MySQL TIME values returned by PyMySQL to datetime.time.

    PyMySQL commonly decodes a MySQL TIME column as datetime.timedelta.
    Slot generation and availability comparisons need datetime.time values.
    """
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        return value.time()
    if isinstance(value, datetime.time):
        return value
    if isinstance(value, datetime.timedelta):
        seconds = int(value.total_seconds()) % 86400
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return datetime.time(hours, minutes, seconds)
    if isinstance(value, str):
        return datetime.time.fromisoformat(value.strip())
    raise TypeError(f'Unsupported MySQL TIME value: {type(value).__name__}')
def booking_rows(uid):
    return query("""SELECT b.*,t.full_name trainee_name,c.full_name coach_name,v.name venue_name,(SELECT p.status FROM payments p WHERE p.booking_id=b.id ORDER BY p.id DESC LIMIT 1) payment_status FROM bookings b JOIN users t ON t.id=b.trainee_id LEFT JOIN users c ON c.id=b.coach_id LEFT JOIN venues v ON v.id=b.venue_id WHERE b.trainee_id=%s OR b.coach_id=%s OR b.organization_id=%s ORDER BY b.start_at DESC""",(uid,uid,uid))
def overlap(resource_col,resource_id,start,end,exclude=None):
    sql=f"SELECT id FROM bookings WHERE {resource_col}=%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s"
    args=[resource_id,end,start]
    if exclude:sql+=' AND id<>%s';args.append(exclude)
    return bool(query(sql,args,one=True))

def safe_reschedule_update(resource_col,resource_id,start,end,booking_id,user_id,party_size=1,capacity=1,original_status='accepted'):
    # A reschedule is another competing reservation. Acquire the same resource
    # and trainee locks as a new booking so it cannot overfill a venue or overlap
    # the trainee's other booking while two approvals happen concurrently.
    if resource_col not in ('coach_id','venue_id'):
        raise ValueError('Unsupported booking resource.')
    c=db();locks=[f'athlora:{resource_col}:{int(resource_id)}',f'athlora:trainee:{int(user_id)}'];acquired=[]
    try:
        with c.cursor() as cur:
            for lock in locks:
                cur.execute('SELECT GET_LOCK(%s,10) acquired',(lock,))
                if not cur.fetchone()['acquired']:raise RuntimeError('Booking system is busy. Please retry.')
                acquired.append(lock)
            cur.execute(f"SELECT COALESCE(SUM(party_size),0) reserved FROM bookings WHERE {resource_col}=%s AND id<>%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s AND (reservation_expires_at IS NULL OR reservation_expires_at>NOW())",(resource_id,booking_id,end,start))
            reserved=int(cur.fetchone()['reserved'] or 0)
            if reserved+int(party_size)>int(capacity):raise ValueError('That slot was just reserved by another player or has reached capacity. Choose another time.')
            cur.execute("SELECT id FROM bookings WHERE trainee_id=%s AND id<>%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s AND (reservation_expires_at IS NULL OR reservation_expires_at>NOW()) LIMIT 1",(user_id,booking_id,end,start))
            if cur.fetchone():raise ValueError('You already have another booking at that time.')
            cur.execute("UPDATE bookings SET start_at=%s,end_at=%s,status=%s WHERE id=%s AND status='reschedule_pending'",(start,end,original_status,booking_id))
            if cur.rowcount!=1:raise ValueError('The booking changed before this reschedule could be approved.')
        c.commit()
    except:c.rollback();raise
    finally:
        for lock in reversed(acquired):
            try:
                with c.cursor() as cur:cur.execute('SELECT RELEASE_LOCK(%s)',(lock,))
            except:pass
        c.close()

def safe_booking_insert(resource_col, resource_id, start, end, sql, args, capacity=1, party_size=1, user_id=None):
    # Serializes all writers for this resource. Capacity is checked inside the same
    # connection/lock, so simultaneous requests cannot oversubscribe a slot.
    if resource_col not in ('coach_id', 'venue_id'):
        raise ValueError('Unsupported booking resource.')
    if party_size < 1 or capacity < 1 or party_size > capacity:
        raise ValueError('Requested party size exceeds this slot capacity.')
    c = db()
    lock = f'athlora:{resource_col}:{int(resource_id)}'
    user_lock = f'athlora:trainee:{int(user_id)}' if user_id is not None else None
    acquired = []
    try:
        with c.cursor() as cur:
            for lock_name in [lock] + ([user_lock] if user_lock else []):
                cur.execute('SELECT GET_LOCK(%s,10) acquired', (lock_name,))
                if not cur.fetchone()['acquired']:
                    raise RuntimeError('Booking system is busy. Please retry.')
                acquired.append(lock_name)
            cur.execute(
                f"UPDATE bookings SET status='cancelled' WHERE {resource_col}=%s AND status IN ('pending','accepted','reschedule_pending') AND reservation_expires_at IS NOT NULL AND reservation_expires_at<=NOW()",
                (resource_id,)
            )
            cur.execute(
                f"SELECT COALESCE(SUM(party_size),0) reserved FROM bookings WHERE {resource_col}=%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s AND (reservation_expires_at IS NULL OR reservation_expires_at>NOW())",
                (resource_id, end, start)
            )
            reserved = int(cur.fetchone()['reserved'] or 0)
            if reserved + party_size > capacity:
                raise ValueError('This slot was just reserved by another player or has reached capacity. Please choose another available time.')
            if user_id is not None:
                cur.execute("SELECT id FROM bookings WHERE trainee_id=%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s AND (reservation_expires_at IS NULL OR reservation_expires_at>NOW()) LIMIT 1", (user_id, end, start))
                if cur.fetchone():
                    raise ValueError('You already have a booking at an overlapping time. Choose another time.')
            cur.execute(sql, args)
            rid = cur.lastrowid
        c.commit()
        return rid
    except:
        c.rollback()
        raise
    finally:
        for lock_name in reversed(acquired):
            try:
                with c.cursor() as cur:
                    cur.execute('SELECT RELEASE_LOCK(%s)', (lock_name,))
            except Exception:
                pass
        c.close()

@app.get('/')
def home():return send_from_directory(FRONT,'index.html')
@app.get('/<path:path>')
def static_files(path):
    if path.startswith('api/'):return err('API route not found.',404)
    return send_from_directory(FRONT,path)
@app.get('/api/health')
def health():
    try:query('SELECT 1',one=True);return jsonify(ok=True,database='connected')
    except Exception as e:return jsonify(ok=False,database='disconnected',error=str(e)),503
@app.get('/api/config')
def config():return jsonify(sentryDsn=os.getenv('SENTRY_DSN',''),razorpayKeyId=os.getenv('RAZORPAY_KEY_ID',''))

@app.post('/api/auth/register')
def register():
    d = request.get_json(silent=True) or {}
    name = str(d.get('name') or '').strip()
    email = str(d.get('email') or '').strip().lower()
    password = str(d.get('password') or '')
    account_type = d.get('accountType', 'trainee')
    organization_name = str(d.get('organizationName') or '').strip()
    location = str(d.get('location') or '').strip() or None
    if not name or len(name) > 120 or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        return err('Enter your name and a valid email address.')
    if len(password) < 10:
        return err('Password must be at least 10 characters.')
    if account_type not in ('trainee', 'coach', 'dual', 'organization'):
        return err('Invalid account type.')
    if account_type == 'organization' and not organization_name:
        return err('Enter your organization name.')
    mode = {'trainee': 'trainee', 'coach': 'coach', 'dual': 'trainee', 'organization': 'organization'}[account_type]
    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO users(full_name,email,password_hash,account_type,active_mode,location_label,organization_name) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                (name, email, generate_password_hash(password), account_type, mode, location, organization_name if account_type == 'organization' else None)
            )
            user_id = cursor.lastrowid
            if account_type in ('coach', 'dual'):
                cursor.execute("INSERT INTO coach_profiles(user_id,headline,experience_years,hourly_rate,activities,categories) VALUES(%s,'Coach profile',0,0,'[]','[]')", (user_id,))
        connection.commit()
    except pymysql.err.IntegrityError:
        connection.rollback()
        return err('An account with this email already exists.', 409)
    except Exception:
        connection.rollback()
        logger.exception('Registration failed.')
        return err('Account could not be created. Check the server log and database schema.', 500)
    finally:
        connection.close()
    user = query('SELECT * FROM users WHERE id=%s', (user_id,), one=True)
    return jsonify(token=token_for(user_id), user=clean_user(user)), 201

@app.post('/api/auth/login')
def login():
    d = request.get_json(silent=True) or {}
    email = str(d.get('email') or '').strip().lower()
    password = str(d.get('password') or '')
    if not email or not password:
        return err('Enter your email and password.', 400)
    user = query('SELECT * FROM users WHERE email=%s', (email,), one=True)
    if not user or not check_password_hash(user['password_hash'], password):
        return err('Email or password is incorrect.', 401)
    return jsonify(token=token_for(user['id']), user=clean_user(user))


@app.get('/api/me')
@auth_required
def me():return jsonify(request.user)
@app.patch('/api/me')
@auth_required
def update_me():
    data = request.get_json(silent=True) or {}
    allowed = ['full_name', 'phone', 'bio', 'avatar_url', 'location_label', 'latitude', 'longitude', 'organization_name', 'active_mode', 'theme']
    modes = {
        'trainee': ['trainee', 'play'],
        'coach': ['coach', 'play'],
        'dual': ['trainee', 'coach', 'play'],
        'organization': ['organization']
    }
    if data.get('active_mode') and data['active_mode'] not in modes.get(request.user['account_type'], []):
        return err('This account cannot use that mode.', 403)
    if 'theme' in data and data['theme'] not in ('light', 'dark'):
        return err('Theme must be light or dark.')
    if 'full_name' in data and (not str(data['full_name']).strip() or len(str(data['full_name'])) > 120):
        return err('Name must contain 1–120 characters.')
    if 'organization_name' in data and request.user['account_type'] != 'organization':
        return err('Only organization accounts can edit the organization name.', 403)
    if 'organization_name' in data and not str(data['organization_name']).strip():
        return err('Organization name cannot be empty.')
    if 'avatar_url' in data and data['avatar_url']:
        avatar = str(data['avatar_url']).strip()
        if len(avatar) > 2048 or not avatar.startswith(('https://', 'http://')):
            return err('Profile photo must be a valid HTTP or HTTPS URL.')
        data['avatar_url'] = avatar
    try:
        if data.get('latitude') not in (None, '') and not -90 <= float(data['latitude']) <= 90:
            return err('Latitude must be between -90 and 90.')
        if data.get('longitude') not in (None, '') and not -180 <= float(data['longitude']) <= 180:
            return err('Longitude must be between -180 and 180.')
    except (TypeError, ValueError):
        return err('Location coordinates must be numeric.')
    sets, values = [], []
    for key in allowed:
        if key in data:
            sets.append(f'{key}=%s')
            value = data[key]
            if key in ('latitude', 'longitude') and value == '': value = None
            values.append(value)
    if sets:
        values.append(request.user['id'])
        run('UPDATE users SET ' + ','.join(sets) + ' WHERE id=%s', values)
    return jsonify(clean_user(query('SELECT * FROM users WHERE id=%s', (request.user['id'],), one=True)))


@app.get('/api/coaches')
def coaches():
    q='%'+request.args.get('q','').strip()+'%'
    rows=query("SELECT u.id,u.full_name,u.location_label,u.latitude,u.longitude,u.bio,cp.headline,cp.experience_years,cp.hourly_rate,cp.activities,cp.categories,cp.verification_status FROM users u JOIN coach_profiles cp ON cp.user_id=u.id WHERE u.account_type IN ('coach','dual') AND (u.full_name LIKE %s OR COALESCE(u.location_label,'') LIKE %s OR COALESCE(cp.headline,'') LIKE %s OR CAST(cp.activities AS CHAR) LIKE %s) ORDER BY u.created_at DESC",(q,q,q,q))
    for r in rows:r['activities']=as_json(r['activities']);r['categories']=as_json(r['categories']);r['hourly_rate']=float(r['hourly_rate']);r['latitude']=float(r['latitude']) if r['latitude'] else None;r['longitude']=float(r['longitude']) if r['longitude'] else None
    return jsonify(rows)
@app.put('/api/coaches/profile')
@auth_required
def coach_profile():
    if request.user['account_type'] not in ('coach', 'dual'):
        return err('Coach account required.', 403)
    data = request.get_json(silent=True) or {}
    try:
        years = int(data.get('experienceYears', 0))
        rate = Decimal(str(data.get('hourlyRate', 0))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    except Exception:
        return err('Experience and hourly rate must be numeric.')
    if years < 0 or years > 80 or rate < 0:
        return err('Enter a valid experience and non-negative hourly rate.')
    activities = list(dict.fromkeys(str(x).strip()[:100] for x in data.get('activities', []) if str(x).strip()))[:30]
    categories = data.get('categories', [])
    valid_categories = {'Dance', 'Esports', 'Sports & Games', 'Combat Training'}
    if not isinstance(categories, list) or any(x not in valid_categories for x in categories):
        return err('Choose supported Athlora categories only.')
    if activities:
        placeholders = ','.join(['%s'] * len(activities))
        allowed = query(f'SELECT DISTINCT name,category FROM activity_subcategories WHERE is_active=1 AND name IN ({placeholders})', tuple(activities))
        allowed_names = {x['name'] for x in allowed}
        if any(x not in allowed_names for x in activities):
            return err('One or more activities are no longer in the shared organization activity list. Refresh and select again.')
        allowed_categories = {x['category'] for x in allowed}
        if not set(categories).issubset(allowed_categories):
            return err('Selected coach categories must match the selected shared activities.')
    run('UPDATE coach_profiles SET headline=%s,experience_years=%s,hourly_rate=%s,activities=%s,categories=%s WHERE user_id=%s',
        (str(data.get('headline', '')).strip()[:180], years, rate, json.dumps(activities), json.dumps(categories), request.user['id']))
    return jsonify(ok=True)

@app.get('/api/coaches/availability')
@auth_required
def get_availability():
    if request.user['account_type'] not in ('coach', 'dual'):
        return err('Coach account required.', 403)
    rows = query('SELECT id,weekday,start_time,end_time,active FROM coach_availability WHERE coach_id=%s ORDER BY weekday,start_time', (request.user['id'],))
    for row in rows:
        row['start_time'] = mysql_time(row['start_time']).strftime('%H:%M') if row['start_time'] is not None else None
        row['end_time'] = mysql_time(row['end_time']).strftime('%H:%M') if row['end_time'] is not None else None
    return jsonify(rows)

@app.put('/api/coaches/availability')
@auth_required
def put_availability():
    if request.user['account_type'] not in ('coach', 'dual'):
        return err('Coach account required.', 403)
    data = request.get_json(silent=True) or {}
    slots = data.get('slots', [])
    if not isinstance(slots, list) or len(slots) > 35:
        return err('Provide up to 35 weekly availability slots.')
    normalized = []
    for slot in slots:
        try:
            weekday = int(slot['weekday'])
            start = datetime.time.fromisoformat(str(slot['start']))
            end = datetime.time.fromisoformat(str(slot['end']))
        except Exception:
            return err('Each availability slot needs a weekday and valid start/end time.')
        if weekday not in range(7) or start >= end:
            return err('Availability weekday or time range is invalid.')
        normalized.append((weekday, start, end))
    for index, first in enumerate(normalized):
        for second in normalized[index + 1:]:
            if first[0] == second[0] and first[1] < second[2] and second[1] < first[2]:
                return err('Availability windows on the same day cannot overlap.')
    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute('DELETE FROM coach_availability WHERE coach_id=%s', (request.user['id'],))
            for weekday, start, end in normalized:
                cursor.execute('INSERT INTO coach_availability(coach_id,weekday,start_time,end_time,active) VALUES(%s,%s,%s,%s,1)', (request.user['id'], weekday, start, end))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return jsonify(ok=True, slots=len(normalized))


@app.get('/api/subcategories')
@auth_required
def list_subcategories():
    category = request.args.get('category', '').strip()
    valid_categories = ('Dance', 'Esports', 'Sports & Games', 'Combat Training')
    if category and category not in valid_categories:
        return err('Choose a supported Athlora category.')
    if category:
        rows = query('SELECT id,category,name,created_by FROM activity_subcategories WHERE is_active=1 AND category=%s ORDER BY name', (category,))
    else:
        rows = query('SELECT id,category,name,created_by FROM activity_subcategories WHERE is_active=1 ORDER BY category,name')
    return jsonify(rows)


@app.post('/api/subcategories')
@auth_required
def create_subcategory():
    if request.user['account_type'] != 'organization':
        return err('Only organization accounts can add shared activity subcategories.', 403)
    data = request.get_json(silent=True) or {}
    category = str(data.get('category') or '').strip()
    name = re.sub(r'\s+', ' ', str(data.get('name') or '').strip())
    valid_categories = ('Dance', 'Esports', 'Sports & Games', 'Combat Training')
    if category not in valid_categories:
        return err('Choose a supported Athlora category.')
    if not name or len(name) > 100 or not re.fullmatch(r"[\w\s&+().'-]+", name, flags=re.UNICODE):
        return err('Enter a subcategory name using letters, numbers, spaces or basic punctuation.')
    run('INSERT INTO activity_subcategories(category,name,created_by,is_active) VALUES(%s,%s,%s,1) ON DUPLICATE KEY UPDATE is_active=1',
        (category, name, request.user['id']))
    row = query('SELECT id,category,name,created_by FROM activity_subcategories WHERE category=%s AND name=%s', (category, name), one=True)
    return jsonify(row), 201


@app.get('/api/venues')
@auth_required
def venues():
    q = request.args.get('q', '').strip()[:200]
    category = request.args.get('category', '').strip()
    subcategory = request.args.get('subcategory', '').strip()
    lat_text, lon_text = request.args.get('lat'), request.args.get('lon')
    valid_categories = ('Dance', 'Esports', 'Sports & Games', 'Combat Training')
    if category and category != 'All' and category not in valid_categories:
        return err('Choose a supported Athlora category.')
    where = ['v.is_active=1']
    args = []
    if q:
        like = '%' + q + '%'
        where.append('(v.name LIKE %s OR v.activity LIKE %s OR v.subcategory LIKE %s OR v.address LIKE %s OR v.category LIKE %s OR COALESCE(u.organization_name, '') LIKE %s)')
        args.extend([like, like, like, like, like, like])
    if category and category != 'All':
        where.append('v.category=%s')
        args.append(category)
    if subcategory and subcategory != 'All':
        where.append('v.subcategory=%s')
        args.append(subcategory)
    distance_expr = None
    if lat_text is not None and lon_text is not None:
        try:
            lat, lon = float(lat_text), float(lon_text)
        except (TypeError, ValueError):
            return err('Location coordinates must be valid numbers.')
        if not -90 <= lat <= 90 or not -180 <= lon <= 180:
            return err('Location coordinates are outside the valid range.')
        distance_expr = '(6371 * ACOS(LEAST(1,GREATEST(-1,COS(RADIANS(%s))*COS(RADIANS(v.latitude))*COS(RADIANS(v.longitude)-RADIANS(%s))+SIN(RADIANS(%s))*SIN(RADIANS(v.latitude))))))'
        args = [lat, lon, lat] + args
        sql = 'SELECT v.*,u.organization_name,u.full_name organization_contact,' + distance_expr + ' AS distance_km FROM venues v JOIN users u ON u.id=v.organization_id WHERE ' + ' AND '.join(where) + ' ORDER BY distance_km ASC,v.created_at DESC LIMIT 250'
    else:
        sql = 'SELECT v.*,u.organization_name,u.full_name organization_contact FROM venues v JOIN users u ON u.id=v.organization_id WHERE ' + ' AND '.join(where) + ' ORDER BY v.created_at DESC LIMIT 250'
    rows = query(sql, tuple(args))
    for row in rows:
        row['latitude'] = float(row['latitude'])
        row['longitude'] = float(row['longitude'])
        row['slot_price'] = float(row['slot_price'])
        if row.get('distance_km') is not None:
            row['distance_km'] = round(float(row['distance_km']), 2)
        row['images'] = as_json(row['images'])
    return jsonify(rows)


@app.get('/api/my/venues')
@auth_required
def my_venues():
    if request.user['account_type'] != 'organization':
        return err('Organization account required.', 403)
    rows = query('SELECT * FROM venues WHERE organization_id=%s ORDER BY created_at DESC', (request.user['id'],))
    for row in rows:
        row['latitude'] = float(row['latitude'])
        row['longitude'] = float(row['longitude'])
        row['slot_price'] = float(row['slot_price'])
        row['images'] = as_json(row['images'])
    return jsonify(rows)


@app.get('/api/venues/<int:vid>')
@auth_required
def venue_detail(vid):
    row=query('SELECT v.*,u.organization_name,u.full_name organization_contact FROM venues v JOIN users u ON u.id=v.organization_id WHERE v.id=%s AND v.is_active=1',(vid,),one=True)
    if not row:return err('Venue not found.',404)
    row['latitude']=float(row['latitude']);row['longitude']=float(row['longitude']);row['slot_price']=float(row['slot_price']);row['images']=as_json(row.get('images'))
    return jsonify(row)


@app.post('/api/venues')
@auth_required
def add_venue():
    if request.user['account_type'] != 'organization':
        return err('Only organization accounts can publish venues.', 403)
    data = request.get_json(silent=True) or {}
    categories = ('Dance', 'Esports', 'Sports & Games', 'Combat Training')
    category = str(data.get('category') or '').strip()
    subcategory = re.sub(r'\s+', ' ', str(data.get('subcategory') or data.get('activity') or '').strip())
    if category not in categories:
        return err('Choose a supported activity category.')
    if not subcategory or len(subcategory) > 100:
        return err('Choose or add a subcategory before publishing the venue.')
    valid_subcategory = query('SELECT id FROM activity_subcategories WHERE category=%s AND name=%s AND is_active=1', (category, subcategory), one=True)
    if not valid_subcategory:
        return err('This subcategory is not in the shared activity list. Add it first, then select it.')
    if not str(data.get('name') or '').strip() or not str(data.get('address') or '').strip():
        return err('Venue name and address are required.')
    try:
        lat, lon = float(data['latitude']), float(data['longitude'])
        price = Decimal(str(data.get('slotPrice', 0))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        duration = int(data.get('slotMinutes', 60))
        capacity = int(data.get('maxCapacity', 1))
        opening = datetime.time.fromisoformat(str(data.get('openingTime') or '09:00'))
        closing = datetime.time.fromisoformat(str(data.get('closingTime') or '21:00'))
        operating_days = data.get('operatingDays', list(range(7)))
    except Exception:
        return err('Venue coordinates, price, capacity and operating hours must be valid.')
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        return err('The selected map coordinates are invalid.')
    if price < 0 or duration < 15 or duration > 720 or capacity < 1 or capacity > 500:
        return err('Price, capacity or slot length is outside the allowed range.')
    if opening >= closing:
        return err('Closing time must be later than opening time.')
    if not isinstance(operating_days, list) or not operating_days or any(int(day) not in range(7) for day in operating_days):
        return err('Select at least one valid operating day.')
    images = data.get('images', [])
    if not isinstance(images, list) or len(images) > 12:
        return err('Add up to 12 venue images.')
    vid = run('INSERT INTO venues(organization_id,name,category,subcategory,activity,description,address,latitude,longitude,outdoor,max_capacity,opening_time,closing_time,operating_days,slot_minutes,slot_price,images) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
        (request.user['id'], str(data['name']).strip()[:180], category, subcategory, str(data.get('activity') or subcategory).strip()[:100], str(data.get('description') or ''), str(data['address']).strip()[:255], lat, lon, bool(data.get('outdoor')), capacity, opening, closing, json.dumps(operating_days), duration, price, json.dumps(images)))
    return jsonify(id=vid, ok=True), 201


@app.patch('/api/venues/<int:vid>')
@auth_required
def edit_venue(vid):
    data = request.get_json(silent=True) or {}
    venue = query('SELECT * FROM venues WHERE id=%s', (vid,), one=True)
    if not venue or venue['organization_id'] != request.user['id'] or request.user['account_type'] != 'organization':
        return err('Venue not found.', 404)
    fields = {'name': 'name', 'description': 'description', 'address': 'address', 'slotPrice': 'slot_price', 'outdoor': 'outdoor', 'isActive': 'is_active', 'subcategory': 'subcategory', 'maxCapacity': 'max_capacity', 'openingTime': 'opening_time', 'closingTime': 'closing_time', 'slotMinutes': 'slot_minutes', 'latitude': 'latitude', 'longitude': 'longitude', 'operatingDays': 'operating_days', 'images': 'images'}
    if 'subcategory' in data:
        sub = str(data['subcategory']).strip()
        if not query('SELECT id FROM activity_subcategories WHERE category=%s AND name=%s AND is_active=1', (venue['category'], sub), one=True):
            return err('Choose a valid subcategory for this venue category.')
    if 'slotPrice' in data:
        try:
            data['slotPrice'] = Decimal(str(data['slotPrice'])).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if data['slotPrice'] < 0:
                return err('Slot price cannot be negative.')
        except Exception:
            return err('Slot price must be a valid number.')
    if 'name' in data and not str(data['name']).strip():
        return err('Venue name cannot be empty.')
    if 'address' in data and not str(data['address']).strip():
        return err('Venue address cannot be empty.')
    for coordinate, low, high in (('latitude', -90, 90), ('longitude', -180, 180)):
        if coordinate in data:
            try: data[coordinate] = float(data[coordinate])
            except (TypeError, ValueError): return err('Venue coordinates must be numeric.')
            if not low <= data[coordinate] <= high: return err('Venue coordinates are outside the valid range.')
    if 'maxCapacity' in data:
        try: data['maxCapacity'] = int(data['maxCapacity'])
        except (TypeError, ValueError): return err('Venue capacity must be a whole number.')
        if not 1 <= data['maxCapacity'] <= 500: return err('Venue capacity must be between 1 and 500.')
    if 'slotMinutes' in data:
        try: data['slotMinutes'] = int(data['slotMinutes'])
        except (TypeError, ValueError): return err('Slot length must be a whole number.')
        if not 15 <= data['slotMinutes'] <= 720: return err('Slot length must be between 15 and 720 minutes.')
    for key in ('openingTime','closingTime'):
        if key in data:
            try: data[key] = datetime.time.fromisoformat(str(data[key]))
            except ValueError: return err('Venue opening and closing times must be valid.')
    if 'images' in data and (not isinstance(data['images'],list) or len(data['images'])>12): return err('Add up to 12 venue images.')
    if 'operatingDays' in data and (not isinstance(data['operatingDays'],list) or not data['operatingDays'] or any(int(x) not in range(7) for x in data['operatingDays'])): return err('Choose at least one valid operating day.')
    sets, values = [], []
    for key, column in fields.items():
        if key in data:
            sets.append(column + '=%s')
            value = data[key]
            if key in ('name', 'subcategory'): value = str(value).strip()[:180 if key == 'name' else 100]
            if key == 'address': value = str(value).strip()[:255]
            if key == 'description': value = str(value)[:5000]
            if key in ('outdoor', 'isActive'): value = bool(value)
            if key in ('images','operatingDays'): value = json.dumps(value)
            values.append(value)
    if sets:
        values.append(vid)
        run('UPDATE venues SET ' + ','.join(sets) + ' WHERE id=%s', values)
    return jsonify(ok=True)


@app.get('/api/coaches/<int:coach_id>/slots')
@auth_required
def coach_available_slots(coach_id):
    try:
        day = datetime.date.fromisoformat(request.args.get('date', ''))
    except ValueError:
        return err('Select a valid date.')
    if day < datetime.date.today():
        return err('Choose a future date.')
    windows = query('SELECT start_time,end_time FROM coach_availability WHERE coach_id=%s AND weekday=%s AND active=1 ORDER BY start_time', (coach_id, (day.weekday()+1)%7))
    slots=[]
    for window in windows:
        current=datetime.datetime.combine(day, mysql_time(window['start_time']))
        finish=datetime.datetime.combine(day, mysql_time(window['end_time']))
        while current + datetime.timedelta(hours=1) <= finish:
            end=current+datetime.timedelta(hours=1)
            busy=overlap('coach_id',coach_id,current,end)
            slots.append({'startAt':current.isoformat(timespec='minutes'),'endAt':end.isoformat(timespec='minutes'),'available':not busy})
            current=end
    return jsonify(slots)

@app.get('/api/venues/<int:vid>/slots')
@auth_required
def venue_available_slots(vid):
    try:
        day=datetime.date.fromisoformat(request.args.get('date',''))
    except ValueError:
        return err('Select a valid date.')
    if day < datetime.date.today():
        return err('Choose a future date.')
    venue=query('SELECT * FROM venues WHERE id=%s AND is_active=1',(vid,),one=True)
    if not venue:return err('Venue not found.',404)
    days=as_json(venue.get('operating_days'),list(range(7)))
    if (day.weekday()+1)%7 not in [int(x) for x in days]:return jsonify([])
    current=datetime.datetime.combine(day,mysql_time(venue['opening_time']));finish=datetime.datetime.combine(day,mysql_time(venue['closing_time']))
    duration=datetime.timedelta(minutes=int(venue['slot_minutes']));capacity=int(venue.get('max_capacity') or 1);slots=[]
    while current+duration<=finish:
        end=current+duration
        rows=query("SELECT COALESCE(SUM(party_size),0) reserved FROM bookings WHERE venue_id=%s AND status IN ('pending','accepted','reschedule_pending') AND start_at<%s AND end_at>%s AND (reservation_expires_at IS NULL OR reservation_expires_at>NOW())",(vid,end,current),one=True)
        remaining=max(0,capacity-int(rows['reserved'] or 0))
        slots.append({'startAt':current.isoformat(timespec='minutes'),'endAt':end.isoformat(timespec='minutes'),'available':remaining>0,'remaining':remaining,'capacity':capacity})
        current=end
    return jsonify(slots)

@app.get('/api/venues/<int:vid>/availability')
def venue_availability(vid):return jsonify(query("SELECT start_at,end_at,status FROM bookings WHERE venue_id=%s AND status IN ('pending','accepted','reschedule_pending') ORDER BY start_at",(vid,)))

def personal_booking_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if request.user['account_type'] == 'organization' or request.user['active_mode'] not in ('trainee', 'play'):
            return err('Switch to Trainee or Just to Play mode to make a booking.', 403)
        return fn(*args, **kwargs)
    return wrapped

@app.post('/api/bookings/coaching')
@auth_required
@personal_booking_required
def request_coaching():
    data = request.get_json(silent=True) or {}
    try:
        coach_id = int(data.get('coachId', 0))
        start, end = dt(data.get('startAt')), dt(data.get('endAt'))
    except Exception as exc:
        return err(str(exc) or 'Enter valid booking start and end times.')
    if coach_id == request.user['id']:
        return err('You cannot book your own coaching profile.')
    if end <= start or start.date() != end.date():
        return err('A coaching session must end after it starts on the same date.')
    coach = query("SELECT cp.hourly_rate FROM coach_profiles cp JOIN users u ON u.id=cp.user_id WHERE cp.user_id=%s AND u.account_type IN ('coach','dual')", (coach_id,), one=True)
    if not coach:
        return err('Coach profile not found.', 404)
    if Decimal(str(coach['hourly_rate'])) <= 0:
        return err('This coach has not published a payable hourly rate yet.', 409)
    availability = query('SELECT start_time,end_time FROM coach_availability WHERE coach_id=%s AND weekday=%s AND active=1', (coach_id, (start.weekday() + 1) % 7))
    if not availability:
        return err('This coach has not published availability for that weekday.', 409)
    start_time, end_time = start.time(), end.time()
    if not any(mysql_time(slot['start_time']) <= start_time and mysql_time(slot['end_time']) >= end_time for slot in availability):
        return err('The requested time is outside this coach’s availability.', 409)
    hours = Decimal(str((end - start).total_seconds() / 3600))
    amount = (Decimal(str(coach['hourly_rate'])) * hours).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    code = 'ATH-' + uuid.uuid4().hex[:9].upper()
    try:
        booking_id = safe_booking_insert('coach_id', coach_id, start, end,
            "INSERT INTO bookings(booking_code,booking_type,trainee_id,coach_id,activity,start_at,end_at,amount,party_size,reservation_expires_at) VALUES(%s,'coaching',%s,%s,%s,%s,%s,%s,1,DATE_ADD(NOW(), INTERVAL 24 HOUR))",
            (code, request.user['id'], coach_id, str(data.get('activity') or 'Coaching')[:100], start, end, amount), capacity=1, party_size=1, user_id=request.user['id'])
    except ValueError as exc:
        return err(str(exc), 409)
    except RuntimeError as exc:
        return err(str(exc), 503)
    notify(coach_id, 'New coaching request', f'{request.user["full_name"]} requested a session.', 'booking')
    return jsonify(id=booking_id, bookingCode=code), 201

@app.post('/api/bookings/venue')
@auth_required
@personal_booking_required
def request_venue():
    data = request.get_json(silent=True) or {}
    try:
        venue_id = int(data.get('venueId', 0))
        start, end = dt(data.get('startAt')), dt(data.get('endAt'))
    except Exception as exc:
        return err(str(exc) or 'Enter valid booking start and end times.')
    venue = query('SELECT * FROM venues WHERE id=%s AND is_active=1', (venue_id,), one=True)
    if not venue:
        return err('Venue not found.', 404)
    if end <= start or start.date() != end.date():
        return err('A venue slot must end after it starts on the same date.')
    if (end - start).total_seconds() != int(venue['slot_minutes']) * 60:
        return err(f'This venue accepts {venue["slot_minutes"]}-minute slots.')
    try:
        party_size = int(data.get('partySize', 1))
    except (TypeError, ValueError):
        return err('Party size must be a whole number.')
    capacity = int(venue.get('max_capacity') or 1)
    if party_size < 1 or party_size > capacity:
        return err(f'This venue allows up to {capacity} player(s) per slot.')
    if venue.get('operating_days'):
        days = as_json(venue['operating_days'], list(range(7)))
        if (start.weekday() + 1) % 7 not in [int(x) for x in days]:
            return err('This venue is closed on the selected day.', 409)
    if start.time() < mysql_time(venue['opening_time']) or end.time() > mysql_time(venue['closing_time']):
        return err('The selected time is outside this venue’s opening hours.', 409)
    amount = (Decimal(str(venue['slot_price'])) * party_size).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if amount <= 0:
        return err('This venue has no payable slot price configured. Contact the organization.')
    code = 'ATH-' + uuid.uuid4().hex[:9].upper()
    try:
        booking_id = safe_booking_insert('venue_id', venue_id, start, end,
            "INSERT INTO bookings(booking_code,booking_type,trainee_id,venue_id,organization_id,activity,start_at,end_at,amount,party_size,reservation_expires_at) VALUES(%s,'venue',%s,%s,%s,%s,%s,%s,%s,%s,DATE_ADD(NOW(), INTERVAL 24 HOUR))",
            (code, request.user['id'], venue_id, venue['organization_id'], venue['activity'], start, end, amount, party_size), capacity=capacity, party_size=party_size, user_id=request.user['id'])
    except ValueError as exc:
        return err(str(exc), 409)
    except RuntimeError as exc:
        return err(str(exc), 503)
    notify(venue['organization_id'], 'New venue booking', f'{request.user["full_name"]} requested {venue["name"]}.', 'booking')
    return jsonify(id=booking_id, bookingCode=code), 201


@app.get('/api/bookings')
@auth_required
def get_bookings():
    rows=booking_rows(request.user['id'])
    for x in rows:x['amount']=float(x['amount']);x['coach_share']=float(x.get('coach_share') or 0);x['organization_share']=float(x.get('organization_share') or 0)
    return jsonify(rows)
@app.patch('/api/bookings/<int:bid>/decision')
@auth_required
def booking_decision(bid):
    data = request.get_json(silent=True) or {}
    booking = query('SELECT * FROM bookings WHERE id=%s', (bid,), one=True)
    if not booking:
        return err('Booking not found.', 404)
    allowed = ((booking['booking_type'] == 'coaching' and booking['coach_id'] == request.user['id']) or
               (booking['booking_type'] == 'venue' and booking['organization_id'] == request.user['id'] and request.user['account_type'] == 'organization'))
    if not allowed:
        return err('Only the assigned coach or venue organization can decide this request.', 403)
    if booking['status'] != 'pending':
        return err('This booking is no longer awaiting a decision.', 409)
    action = data.get('decision') or data.get('action')
    status = {'accept': 'accepted', 'accepted': 'accepted', 'decline': 'declined', 'declined': 'declined'}.get(action)
    if not status:
        return err('Decision must be accept or decline.')
    connection = db()
    try:
        with connection.cursor() as cursor:
            if status == 'accepted':
                cursor.execute("UPDATE bookings SET status=%s,reservation_expires_at=DATE_ADD(NOW(), INTERVAL 15 MINUTE) WHERE id=%s AND status='pending'", (status, bid))
            else:
                cursor.execute("UPDATE bookings SET status=%s,reservation_expires_at=NULL WHERE id=%s AND status='pending'", (status, bid))
            if cursor.rowcount != 1:
                connection.rollback()
                return err('This booking was already handled.', 409)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    notify(booking['trainee_id'], 'Booking ' + status, f'Your booking {booking["booking_code"]} was {status}.', 'booking')
    return jsonify(ok=True, status=status)

@app.post('/api/bookings/<int:bid>/reschedule')
@auth_required
@personal_booking_required
def reschedule(bid):
    booking = query('SELECT * FROM bookings WHERE id=%s', (bid,), one=True)
    if not booking or booking['trainee_id'] != request.user['id']:
        return err('Only the trainee who owns this booking can request a reschedule.', 403)
    if booking['status'] not in ('pending', 'accepted'):
        return err('This booking cannot be rescheduled now.', 409)
    if query("SELECT id FROM reschedule_requests WHERE booking_id=%s AND status='pending' LIMIT 1",(bid,),one=True):
        return err('A reschedule request is already waiting for a decision.',409)
    data = request.get_json(silent=True) or {}
    try:
        start, end = dt(data.get('startAt')), dt(data.get('endAt'))
    except Exception as exc:
        return err(str(exc) or 'Enter valid proposed start and end times.')
    if end <= start or start.date() != end.date():
        return err('The proposed booking must end after it starts on the same date.')
    if (end - start) != (booking['end_at'] - booking['start_at']):
        return err('A reschedule must keep the original booking duration.')
    if booking['booking_type'] == 'coaching':
        availability = query('SELECT start_time,end_time FROM coach_availability WHERE coach_id=%s AND weekday=%s AND active=1', (booking['coach_id'], (start.weekday() + 1) % 7))
        if not any(mysql_time(slot['start_time']) <= start.time() and mysql_time(slot['end_time']) >= end.time() for slot in availability):
            return err('The proposed time is outside the coach’s published availability.', 409)
    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO reschedule_requests(booking_id,requested_by,proposed_start,proposed_end,note,original_status) VALUES(%s,%s,%s,%s,%s,%s)', (bid, request.user['id'], start, end, str(data.get('note') or '')[:1000], booking['status']))
            request_id = cursor.lastrowid
            cursor.execute("UPDATE bookings SET status='reschedule_pending' WHERE id=%s", (bid,))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    notify(booking['coach_id'] or booking['organization_id'], 'Reschedule requested', 'A trainee proposed a new time.', 'booking')
    return jsonify(id=request_id, ok=True), 201

@app.get('/api/reschedules')
@auth_required
def list_reschedules():
    return jsonify(query('SELECT r.*,b.booking_code,b.coach_id,b.organization_id,b.trainee_id FROM reschedule_requests r JOIN bookings b ON b.id=r.booking_id WHERE b.trainee_id=%s OR b.coach_id=%s OR b.organization_id=%s ORDER BY r.created_at DESC', (request.user['id'], request.user['id'], request.user['id'])))

@app.patch('/api/reschedules/<int:rid>')
@auth_required
def decide_reschedule(rid):
    data = request.get_json(silent=True) or {}
    reschedule_request = query('SELECT r.id reschedule_id,r.booking_id,r.requested_by,r.proposed_start,r.proposed_end,r.note,r.original_status,r.status reschedule_status,r.created_at,b.booking_type,b.coach_id,b.organization_id,b.trainee_id,b.venue_id,b.party_size,v.max_capacity FROM reschedule_requests r JOIN bookings b ON b.id=r.booking_id LEFT JOIN venues v ON v.id=b.venue_id WHERE r.id=%s', (rid,), one=True)
    if not reschedule_request or request.user['id'] not in (reschedule_request['coach_id'], reschedule_request['organization_id']):
        return err('Only the assigned coach or organization can decide.', 403)
    if reschedule_request['reschedule_status'] != 'pending':
        return err('Request already handled.', 409)
    accept = (data.get('decision') or data.get('action')) in ('accept', 'accepted')
    if accept:
        resource = 'coach_id' if reschedule_request['booking_type'] == 'coaching' else 'venue_id'
        resource_id = reschedule_request['coach_id'] if resource == 'coach_id' else reschedule_request['venue_id']
        if resource == 'coach_id':
            slots = query('SELECT start_time,end_time FROM coach_availability WHERE coach_id=%s AND weekday=%s AND active=1', (resource_id, (reschedule_request['proposed_start'].weekday() + 1) % 7))
            if not any(mysql_time(slot['start_time']) <= reschedule_request['proposed_start'].time() and mysql_time(slot['end_time']) >= reschedule_request['proposed_end'].time() for slot in slots):
                return err('The proposed time is outside the coach’s published availability.', 409)
        try:
            safe_reschedule_update(resource, resource_id, reschedule_request['proposed_start'], reschedule_request['proposed_end'], reschedule_request['booking_id'], reschedule_request['trainee_id'], reschedule_request.get('party_size') or 1, 1 if resource == 'coach_id' else (reschedule_request.get('max_capacity') or 1), reschedule_request['original_status'])
        except ValueError as exc:
            return err(str(exc), 409)
        except RuntimeError as exc:
            return err(str(exc), 503)
    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT status FROM reschedule_requests WHERE id=%s FOR UPDATE', (rid,))
            locked = cursor.fetchone()
            if not locked or locked['status'] != 'pending':
                connection.rollback()
                return err('Reschedule request was already handled.', 409)
            if not accept:
                cursor.execute('UPDATE bookings SET status=%s WHERE id=%s AND status=\'reschedule_pending\'', (reschedule_request['original_status'], reschedule_request['booking_id']))
            cursor.execute('UPDATE reschedule_requests SET status=%s WHERE id=%s AND status=\'pending\'', ('accepted' if accept else 'declined', rid))
            if cursor.rowcount != 1:
                connection.rollback()
                return err('Reschedule request was already handled.', 409)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    notify(reschedule_request['trainee_id'], 'Reschedule ' + ('accepted' if accept else 'declined'), 'Your reschedule request has been processed.', 'booking')
    return jsonify(ok=True, status='accepted' if accept else 'declined')


@app.get('/api/notifications')
@auth_required
def notifications():return jsonify(query('SELECT * FROM notifications WHERE user_id=%s ORDER BY created_at DESC LIMIT 100',(request.user['id'],)))
@app.patch('/api/notifications/<int:nid>/read')
@auth_required
def read_notification(nid):run('UPDATE notifications SET read_at=NOW() WHERE id=%s AND user_id=%s',(nid,request.user['id']));return jsonify(ok=True)
@app.get('/api/payments')
@auth_required
def payment_history():
    rows = query('SELECT p.id,p.booking_id,p.provider,p.provider_order_id,p.provider_payment_id,p.payment_method,p.failure_reason,p.amount,p.coach_credit,p.organization_credit,p.status,p.created_at,b.booking_code,b.booking_type,b.activity,b.start_at FROM payments p JOIN bookings b ON b.id=p.booking_id WHERE p.payer_id=%s ORDER BY p.created_at DESC', (request.user['id'],))
    return jsonify(rows)

@app.get('/api/transactions')
@auth_required
def transactions():
    uid=request.user['id']; current_mode=request.user['active_mode']
    if current_mode=='organization':
        ledger=query("SELECT COALESCE(SUM(CASE WHEN entry_type='credit' THEN amount ELSE -amount END),0) balance FROM organization_ledger WHERE organization_id=%s",(uid,),one=True)
        rows=query("SELECT p.id,p.status transaction_type,p.status payment_status,CASE WHEN p.status='captured' THEN p.organization_credit ELSE p.amount END amount,p.amount gross_amount,p.provider,p.provider_order_id,p.provider_payment_id,p.payment_method,p.failure_reason,p.created_at,b.booking_code,b.booking_type,b.activity,CASE WHEN p.provider='demo_qr' THEN 'SIMULATED DEMO payment' WHEN b.booking_type='venue' THEN 'Venue booking proceeds' ELSE 'Platform coaching share' END description FROM payments p JOIN bookings b ON b.id=p.booking_id WHERE (b.booking_type='venue' AND b.organization_id=%s) OR EXISTS(SELECT 1 FROM organization_ledger l WHERE l.payment_id=p.id AND l.organization_id=%s) ORDER BY p.created_at DESC",(uid,uid))
        balance=float(ledger['balance'] or 0)
    elif current_mode=='coach':
        ledger=query("SELECT COALESCE(SUM(CASE WHEN entry_type='credit' THEN amount ELSE -amount END),0) balance FROM coach_ledger WHERE coach_id=%s",(uid,),one=True)
        rows=query("SELECT p.id,p.status transaction_type,p.status payment_status,CASE WHEN p.status='captured' THEN p.coach_credit ELSE p.amount END amount,p.amount gross_amount,p.provider,p.provider_order_id,p.provider_payment_id,p.payment_method,p.failure_reason,p.created_at,b.booking_code,b.booking_type,b.activity,CASE WHEN p.provider='demo_qr' THEN 'SIMULATED DEMO coaching payment' ELSE 'Coaching session payment' END description FROM payments p JOIN bookings b ON b.id=p.booking_id WHERE b.booking_type='coaching' AND b.coach_id=%s ORDER BY p.created_at DESC",(uid,))
        balance=float(ledger['balance'] or 0)
    else:
        rows=query("SELECT p.id,p.status transaction_type,p.status payment_status,p.amount,p.amount gross_amount,p.provider,p.provider_order_id,p.provider_payment_id,p.payment_method,p.failure_reason,p.created_at,b.booking_code,b.booking_type,b.activity,CASE WHEN p.provider='demo_qr' THEN 'SIMULATED DEMO booking payment' ELSE 'Your booking payment' END description FROM payments p JOIN bookings b ON b.id=p.booking_id WHERE p.payer_id=%s ORDER BY p.created_at DESC",(uid,))
        balance=sum(float(x['amount']) for x in rows if x['payment_status']=='captured')
    for row in rows: row['amount']=float(row['amount']); row['gross_amount']=float(row.get('gross_amount') or row['amount'])
    return jsonify(balance=balance,mode=current_mode,entries=rows)

@app.get('/api/coach/earnings')
@auth_required
def coach_earnings():
    rows=query('SELECT * FROM coach_ledger WHERE coach_id=%s ORDER BY created_at DESC',(request.user['id'],));return jsonify(balance=float(sum((x['amount'] if x['entry_type']=='credit' else -x['amount']) for x in rows)),entries=rows)
@app.get('/api/ledger')
@auth_required
def org_ledger():
    rows=query('SELECT * FROM organization_ledger WHERE organization_id=%s ORDER BY created_at DESC',(request.user['id'],));return jsonify(balance=float(sum((x['amount'] if x['entry_type']=='credit' else -x['amount']) for x in rows)),entries=rows)

def athlora_public_base_url():
    """Return a URL the phone can open when it scans the demo QR code.

    ATHLORA_PUBLIC_URL overrides discovery. Locally, if the browser opened
    localhost, infer the PC's LAN address; Flask must listen on 0.0.0.0.
    On Render, request.host_url is the deployed HTTPS origin.
    """
    configured = os.getenv('ATHLORA_PUBLIC_URL', '').strip().rstrip('/')
    if configured:
        return configured
    base = request.host_url.rstrip('/')
    host = request.host.split(':', 1)[0].strip('[]')
    if host in ('localhost', '127.0.0.1', '0.0.0.0'):
        lan_ip = None
        try:
            probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            probe.connect(('8.8.8.8', 80))
            lan_ip = probe.getsockname()[0]
            probe.close()
        except Exception:
            try:
                lan_ip = socket.gethostbyname(socket.gethostname())
            except Exception:
                lan_ip = None
        if lan_ip and not lan_ip.startswith('127.'):
            port = request.environ.get('SERVER_PORT') or '5000'
            return f'http://{lan_ip}:{port}'
    return base


def demo_payment_page(title, message, amount=None, booking_code=None, token=None,
                      pending=False, expires_at=None, tone='normal'):
    """Standalone phone page opened by Google Lens; deliberately only PAY/DON'T PAY."""
    title_h = html.escape(str(title))
    message_h = html.escape(str(message))
    amount_h = f"₹{Decimal(str(amount)).quantize(Decimal('0.01')):,.2f}" if amount is not None else ''
    booking_h = html.escape(str(booking_code or ''))
    expiry_h = html.escape(expires_at.strftime('%d %b %Y, %I:%M %p') if hasattr(expires_at, 'strftime') else str(expires_at or ''))
    status_color = '#17634d' if tone == 'success' else ('#9b5b22' if tone == 'warning' else '#183f34')
    actions = ''
    if pending and token:
        action = f'/demo-pay/{html.escape(token, quote=True)}/decision'
        actions = f'''<form method="post" action="{action}" class="actions">
          <button class="pay" type="submit" name="decision" value="pay">PAY</button>
          <button class="no-pay" type="submit" name="decision" value="dont_pay">DON'T PAY</button>
        </form>'''
    booking_line = f'<p class="booking">Booking reference: <strong>{booking_h}</strong></p>' if booking_h else ''
    expiry_line = f'<p class="expiry">This QR expires at {expiry_h}.</p>' if pending and expiry_h else ''
    content = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Athlora demo payment</title><style>
      *{{box-sizing:border-box}}body{{margin:0;min-height:100vh;background:#edf5ef;color:#172720;font-family:Arial,sans-serif;display:grid;place-items:center;padding:20px}}.card{{width:min(100%,440px);background:#fff;border:1px solid #e0e9e2;border-radius:24px;padding:30px;box-shadow:0 18px 55px #183f3415;text-align:center}}.brand{{font-weight:800;letter-spacing:-.5px;color:#174b3d;font-size:22px}}.tag{{display:inline-block;margin:22px 0 10px;padding:7px 12px;border-radius:99px;background:#eff7f1;color:#386c59;font-size:11px;letter-spacing:1.5px;font-weight:700}}h1{{font-size:26px;margin:5px 0 12px}}.amount{{font-size:42px;line-height:1.15;font-weight:800;color:#174b3d;margin:22px 0}}.message{{font-size:15px;color:#65736b;line-height:1.55}}.booking,.expiry{{font-size:12px;color:#77847c}}.actions{{display:grid;gap:12px;margin-top:28px}}button{{height:54px;border:0;border-radius:14px;font-size:17px;font-weight:800;cursor:pointer}}.pay{{background:#174b3d;color:#fff}}.no-pay{{background:#eef2ef;color:#263b31}}.notice{{border-radius:12px;background:#f5f8f5;padding:12px;color:#6b786f;font-size:12px;line-height:1.5;margin-top:22px}}.state{{display:inline-block;margin-top:18px;padding:8px 14px;border-radius:99px;background:#edf6ef;color:{status_color};font-size:12px;font-weight:700}}.foot{{font-size:11px;color:#97a29a;margin-top:22px}}</style></head><body><main class="card"><div class="brand">athlora.</div><div class="tag">DEMO PAYMENT</div><h1>{title_h}</h1><div class="amount">{amount_h}</div><p class="message">{message_h}</p>{booking_line}{expiry_line}{actions}<div class="notice">DEMO ONLY — no UPI transfer, bank charge or real money movement takes place. This page only records your choice in the Athlora test database.</div><div class="foot">Athlora · Demonstration transaction</div></main></body></html>'''
    response = Response(content, mimetype='text/html')
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


@app.post('/api/demo-payments/create')
@auth_required
@personal_booking_required
def create_demo_payment():
    if os.getenv('DEMO_QR_PAYMENTS', '1').strip().lower() not in ('1', 'true', 'yes', 'on'):
        return err('Athlora demo QR payments are disabled on this server.', 503)
    data = request.get_json(silent=True) or {}
    try:
        booking_id = int(data.get('bookingId') or 0)
    except (TypeError, ValueError):
        return err('Choose a valid booking.')
    connection = db()
    token = secrets.token_urlsafe(32)
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT * FROM bookings WHERE id=%s FOR UPDATE', (booking_id,))
            booking = cursor.fetchone()
            if not booking or int(booking['trainee_id']) != int(request.user['id']):
                connection.rollback(); return err('Booking not found for this account.', 404)
            if booking['status'] != 'accepted':
                connection.rollback(); return err('Only accepted bookings can be paid.', 409)
            if booking.get('reservation_expires_at') and booking['reservation_expires_at'] <= datetime.datetime.now():
                cursor.execute("UPDATE bookings SET status='cancelled' WHERE id=%s AND status='accepted'", (booking_id,))
                connection.commit(); return err('The booking hold expired. Request another slot.', 409)
            cursor.execute("SELECT id FROM payments WHERE booking_id=%s AND status='captured' LIMIT 1", (booking_id,))
            if cursor.fetchone():
                connection.rollback(); return err('This booking has already been paid.', 409)
            amount = Decimal(str(booking['amount'])).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if amount <= 0:
                connection.rollback(); return err('This booking has no payable amount.', 409)
            if booking['booking_type'] == 'coaching':
                platform_id = os.getenv('PLATFORM_ORGANIZATION_ID', '').strip()
                if not platform_id:
                    connection.rollback(); return err('Set PLATFORM_ORGANIZATION_ID to a registered platform organization before recording the 40% coaching share.', 503)
                cursor.execute("SELECT id FROM users WHERE id=%s AND account_type='organization'", (platform_id,))
                if not cursor.fetchone():
                    connection.rollback(); return err('PLATFORM_ORGANIZATION_ID must identify a registered organization account.', 503)
            cursor.execute("UPDATE payments p JOIN demo_payment_sessions s ON s.payment_id=p.id SET p.status='failed',p.failure_reason='QR replaced by a newer demo payment request' WHERE s.booking_id=%s AND s.status='pending'", (booking_id,))
            cursor.execute("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE booking_id=%s AND status='pending'", (booking_id,))
            order_ref = 'ATHDEMO-' + uuid.uuid4().hex[:20].upper()
            cursor.execute("INSERT INTO payments(booking_id,payer_id,provider,provider_order_id,amount,status,payment_method) VALUES(%s,%s,'demo_qr',%s,%s,'created','demo_qr')", (booking_id, request.user['id'], order_ref, amount))
            payment_id = cursor.lastrowid
            token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
            cursor.execute("INSERT INTO demo_payment_sessions(token_hash,payment_id,booking_id,payer_id,amount,status,expires_at) VALUES(%s,%s,%s,%s,%s,'pending',DATE_ADD(NOW(),INTERVAL 10 MINUTE))", (token_hash, payment_id, booking_id, request.user['id'], amount))
            session_id = cursor.lastrowid
            cursor.execute('SELECT expires_at FROM demo_payment_sessions WHERE id=%s', (session_id,))
            expires_at = cursor.fetchone()['expires_at']
        connection.commit()
    except Exception:
        connection.rollback()
        logger.exception('Could not create Athlora demo QR payment session.')
        return err('Could not create the demo QR payment. Check the database migration 004 and try again.', 500)
    finally:
        connection.close()
    base = athlora_public_base_url()
    qr_url = f'{base}/demo-pay/{token}'
    return jsonify(ok=True, demo=True, sessionId=session_id, amount=float(amount), currency='INR', bookingCode=booking['booking_code'], qrUrl=qr_url, expiresAt=expires_at.isoformat() if expires_at else None, message='Scan with Google Lens. The phone page will show only PAY and DON\'T PAY.'), 201


@app.get('/api/demo-payments/<int:session_id>/status')
@auth_required
@personal_booking_required
def demo_payment_status(session_id):
    row = query('SELECT s.id,s.payer_id,s.amount,s.status,s.expires_at,b.booking_code FROM demo_payment_sessions s JOIN bookings b ON b.id=s.booking_id WHERE s.id=%s', (session_id,), one=True)
    if not row or int(row['payer_id']) != int(request.user['id']):
        return err('Demo payment session not found.', 404)
    if row['status'] == 'pending' and row['expires_at'] <= datetime.datetime.now():
        run("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE id=%s AND status='pending'", (session_id,))
        run("UPDATE payments SET status='failed',failure_reason='Demo QR expired before a choice was made' WHERE id=(SELECT payment_id FROM demo_payment_sessions WHERE id=%s) AND status='created'", (session_id,))
        row['status'] = 'expired'
    return jsonify(id=row['id'], amount=float(row['amount']), status=row['status'], bookingCode=row['booking_code'], expiresAt=row['expires_at'].isoformat() if row['expires_at'] else None)


@app.get('/demo-pay/<token>')
def demo_payment_phone_page(token):
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    row = query('SELECT s.*,b.booking_code,b.activity FROM demo_payment_sessions s JOIN bookings b ON b.id=s.booking_id WHERE s.token_hash=%s', (token_hash,), one=True)
    if not row:
        return demo_payment_page('QR not found', 'This Athlora demo payment link is invalid or has already been removed.', tone='warning'), 404
    if row['status'] == 'pending' and row['expires_at'] <= datetime.datetime.now():
        run("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE id=%s AND status='pending'", (row['id'],))
        run("UPDATE payments SET status='failed',failure_reason='Demo QR expired before a choice was made' WHERE id=%s AND status='created'", (row['payment_id'],))
        row['status'] = 'expired'
    if row['status'] == 'pending':
        return demo_payment_page('Do you want to pay?', 'Review the amount and choose whether to continue. No real money will be transferred.', row['amount'], row['booking_code'], token, True, row['expires_at'])
    states = {
        'paid': ('Demo payment recorded', 'You selected PAY. Athlora recorded a simulated successful payment. No real money was transferred.', 'success'),
        'cancelled': ('Payment not made', 'You selected DON\'T PAY. The booking remains unpaid and can be paid later.', 'warning'),
        'expired': ('QR expired', 'This demo QR has expired. Return to Athlora and create a new QR.', 'warning')
    }
    title, message, tone = states.get(row['status'], ('Payment unavailable', 'This payment session is no longer active.', 'warning'))
    return demo_payment_page(title, message, row['amount'], row['booking_code'], tone=tone)


@app.post('/demo-pay/<token>/decision')
def demo_payment_phone_decision(token):
    decision = str(request.form.get('decision') or '').strip().lower()
    if decision not in ('pay', 'dont_pay'):
        return demo_payment_page('Choose an option', 'Use PAY or DON\'T PAY to continue.', tone='warning'), 400
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    connection = db()
    notify_ids = []
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT s.*,b.booking_code,b.booking_type,b.status booking_status,b.trainee_id,b.coach_id,b.organization_id,b.reservation_expires_at,p.status payment_status FROM demo_payment_sessions s JOIN bookings b ON b.id=s.booking_id JOIN payments p ON p.id=s.payment_id WHERE s.token_hash=%s FOR UPDATE', (token_hash,))
            row = cursor.fetchone()
            if not row:
                connection.rollback(); return demo_payment_page('QR not found', 'This Athlora demo payment link is invalid.', tone='warning'), 404
            amount = Decimal(str(row['amount'])).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if row['status'] != 'pending':
                connection.rollback()
                return demo_payment_page('Payment already processed', 'This QR has already been used. Return to Athlora to view the transaction status.', amount, row['booking_code'], tone='warning')
            if row['expires_at'] <= datetime.datetime.now() or (row['reservation_expires_at'] and row['reservation_expires_at'] <= datetime.datetime.now()):
                cursor.execute("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE id=%s", (row['id'],))
                cursor.execute("UPDATE payments SET status='failed',failure_reason='Demo QR or booking hold expired' WHERE id=%s AND status='created'", (row['payment_id'],))
                connection.commit()
                return demo_payment_page('QR expired', 'This payment window expired. Return to Athlora and request a new payment QR.', amount, row['booking_code'], tone='warning')
            if row['booking_status'] != 'accepted' or row['payment_status'] != 'created':
                cursor.execute("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE id=%s", (row['id'],))
                cursor.execute("UPDATE payments SET status='failed',failure_reason='Booking is no longer payable' WHERE id=%s AND status='created'", (row['payment_id'],))
                connection.commit()
                return demo_payment_page('Payment unavailable', 'This booking is no longer payable. Return to Athlora for the latest booking status.', amount, row['booking_code'], tone='warning')
            if decision == 'dont_pay':
                cursor.execute("UPDATE demo_payment_sessions SET status='cancelled',updated_at=NOW() WHERE id=%s AND status='pending'", (row['id'],))
                cursor.execute("UPDATE payments SET status='cancelled',payment_method='demo_qr',failure_reason='User selected DON\'T PAY in Athlora demo QR' WHERE id=%s AND status='created'", (row['payment_id'],))
                connection.commit()
                return demo_payment_page('Payment not made', 'You selected DON\'T PAY. The booking remains unpaid. You can create a new QR from Athlora whenever you are ready.', amount, row['booking_code'], tone='warning')
            cursor.execute("SELECT id FROM payments WHERE booking_id=%s AND status='captured' AND id<>%s LIMIT 1", (row['booking_id'], row['payment_id']))
            if cursor.fetchone():
                cursor.execute("UPDATE demo_payment_sessions SET status='expired',updated_at=NOW() WHERE id=%s", (row['id'],))
                cursor.execute("UPDATE payments SET status='failed',failure_reason='Another payment was already recorded for this booking' WHERE id=%s AND status='created'", (row['payment_id'],))
                connection.commit()
                return demo_payment_page('Already paid', 'A payment has already been recorded for this booking. No second payment was created.', amount, row['booking_code'], tone='warning')
            coach_credit = Decimal('0.00')
            org_credit = Decimal('0.00')
            if row['booking_type'] == 'coaching':
                platform_id = os.getenv('PLATFORM_ORGANIZATION_ID', '').strip()
                if not platform_id:
                    connection.rollback()
                    return demo_payment_page('Payment setup incomplete', 'The Athlora platform organization is not configured for the 40% coaching allocation. Please return to the website and contact the administrator.', amount, row['booking_code'], tone='warning'), 503
                cursor.execute("SELECT id FROM users WHERE id=%s AND account_type='organization'", (platform_id,))
                if not cursor.fetchone():
                    connection.rollback()
                    return demo_payment_page('Payment setup incomplete', 'The configured platform organization account could not be found. Please contact the Athlora administrator.', amount, row['booking_code'], tone='warning'), 503
                coach_credit = (amount * Decimal('0.60')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                org_credit = amount - coach_credit
                cursor.execute("UPDATE payments SET status='captured',payment_method='demo_qr',provider_payment_id=%s,coach_credit=%s,organization_credit=%s,failure_reason=NULL WHERE id=%s AND status='created'", ('DEMO-' + uuid.uuid4().hex[:24], coach_credit, org_credit, row['payment_id']))
                cursor.execute("INSERT INTO coach_ledger(coach_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'DEMO QR payment: 60% coach share')", (row['coach_id'], row['booking_id'], row['payment_id'], coach_credit))
                cursor.execute("INSERT INTO organization_ledger(organization_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'DEMO QR payment: 40% platform share')", (int(platform_id), row['booking_id'], row['payment_id'], org_credit))
                notify_ids.extend([row['coach_id'], int(platform_id)])
            else:
                if not row['organization_id']:
                    connection.rollback()
                    return demo_payment_page('Payment setup incomplete', 'This venue has no organization account for its payment allocation. Please contact the organization.', amount, row['booking_code'], tone='warning'), 503
                org_credit = amount
                cursor.execute("UPDATE payments SET status='captured',payment_method='demo_qr',provider_payment_id=%s,coach_credit=0,organization_credit=%s,failure_reason=NULL WHERE id=%s AND status='created'", ('DEMO-' + uuid.uuid4().hex[:24], org_credit, row['payment_id']))
                cursor.execute("INSERT INTO organization_ledger(organization_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'DEMO QR payment: 100% venue proceeds')", (row['organization_id'], row['booking_id'], row['payment_id'], org_credit))
                notify_ids.append(row['organization_id'])
            cursor.execute("UPDATE demo_payment_sessions SET status='paid',updated_at=NOW() WHERE id=%s AND status='pending'", (row['id'],))
            notify_ids.append(row['trainee_id'])
        connection.commit()
    except Exception:
        connection.rollback()
        logger.exception('Athlora demo QR payment decision failed.')
        return demo_payment_page('Could not record payment', 'The demo payment could not be recorded. Please return to Athlora and try again.', tone='warning'), 500
    finally:
        connection.close()
    for uid in sorted(set(x for x in notify_ids if x)):
        notify(uid, 'Athlora demo payment recorded', f'DEMO payment for booking {row["booking_code"]} was simulated successfully. No real money was transferred.', 'payment')
    return demo_payment_page('Demo payment recorded', 'You selected PAY. Athlora recorded a simulated successful payment. No real money was transferred.', amount, row['booking_code'], tone='success')



@app.post('/api/payments/create-order')
@auth_required
@personal_booking_required
def create_order():
    data = request.get_json(silent=True) or {}
    booking = query('SELECT * FROM bookings WHERE id=%s', (data.get('bookingId'),), one=True)
    if not booking or booking['trainee_id'] != request.user['id'] or booking['status'] != 'accepted':
        return err('Only your accepted bookings can be paid.', 409)
    if booking.get('reservation_expires_at') and booking['reservation_expires_at'] <= datetime.datetime.now():
        run("UPDATE bookings SET status='cancelled' WHERE id=%s AND status='accepted'", (booking['id'],))
        return err('The payment window expired and the slot has been released. Please request another time.', 409)
    if query("SELECT id FROM payments WHERE booking_id=%s AND status='captured' LIMIT 1", (booking['id'],), one=True):
        return err('This booking has already been paid.', 409)
    key, secret = os.getenv('RAZORPAY_KEY_ID', '').strip(), os.getenv('RAZORPAY_KEY_SECRET', '').strip()
    if not key or not secret:
        return err('Razorpay test keys are not configured on the server.', 503)
    if Decimal(str(booking['amount'])) <= 0:
        return err('This booking does not have a payable amount.', 409)
    if booking['booking_type'] == 'coaching':
        platform_id = os.getenv('PLATFORM_ORGANIZATION_ID', '').strip()
        if not platform_id:
            return err('Set PLATFORM_ORGANIZATION_ID to the platform organization account before taking coaching payments.', 503)
        platform = query("SELECT id FROM users WHERE id=%s AND account_type='organization'", (platform_id,), one=True)
        if not platform:
            return err('PLATFORM_ORGANIZATION_ID must refer to a registered organization account.', 503)
    import razorpay
    try:
        client = razorpay.Client(auth=(key, secret))
        amount_paise = int((Decimal(str(booking['amount'])) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        order = client.order.create({'amount': amount_paise, 'currency': 'INR', 'receipt': booking['booking_code']})
        run("INSERT INTO payments(booking_id,payer_id,provider,provider_order_id,amount,status) VALUES(%s,%s,'razorpay',%s,%s,'created')", (booking['id'], request.user['id'], order['id'], booking['amount']))
        return jsonify(keyId=key, amount=order['amount'], currency='INR', orderId=order['id'])
    except Exception:
        logger.exception('Razorpay order creation failed.')
        return err('Razorpay could not create the payment order. Check your test keys and account settings.', 502)

@app.post('/api/payments/verify')
@auth_required
@personal_booking_required
def verify_payment():
    data = request.get_json(silent=True) or {}
    order_id = str(data.get('razorpay_order_id') or '')
    payment_id = str(data.get('razorpay_payment_id') or '')
    signature = str(data.get('razorpay_signature') or '')
    secret = os.getenv('RAZORPAY_KEY_SECRET', '').strip()
    if not (secret and order_id and payment_id and signature):
        return err('Payment verification details are incomplete.', 400)
    expected = hmac.new(secret.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return err('Payment signature verification failed.', 400)
    payment_row = query('SELECT * FROM payments WHERE provider_order_id=%s AND payer_id=%s', (order_id, request.user['id']), one=True)
    if not payment_row:
        return err('Payment order not found.', 404)
    if payment_row['status'] == 'captured':
        return jsonify(ok=True, alreadyProcessed=True)
    try:
        import razorpay
        client = razorpay.Client(auth=(os.getenv('RAZORPAY_KEY_ID', '').strip(), secret))
        gateway_payment = client.payment.fetch(payment_id)
        expected_paise = int((Decimal(str(payment_row['amount'])) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        if gateway_payment.get('order_id') != order_id or int(gateway_payment.get('amount', -1)) != expected_paise or gateway_payment.get('currency') != 'INR':
            return err('Gateway payment details do not match this booking.', 400)
        if gateway_payment.get('status') != 'captured':
            return err('Payment is not captured yet. Complete or capture it in Razorpay before retrying.', 409)
    except Exception:
        logger.exception('Could not confirm payment status with Razorpay.')
        return err('Razorpay payment status could not be confirmed. Please check the provider dashboard before retrying.', 502)

    connection = db()
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT * FROM payments WHERE id=%s FOR UPDATE', (payment_row['id'],))
            locked_payment = cursor.fetchone()
            if not locked_payment:
                return err('Payment order not found.', 404)
            if locked_payment['status'] == 'captured':
                connection.rollback()
                return jsonify(ok=True, alreadyProcessed=True)
            cursor.execute('SELECT * FROM bookings WHERE id=%s FOR UPDATE', (locked_payment['booking_id'],))
            booking = cursor.fetchone()
            if not booking or booking['status'] != 'accepted':
                connection.rollback()
                return err('Booking is no longer payable.', 409)
            amount = Decimal(str(locked_payment['amount'])).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if booking['booking_type'] == 'coaching':
                platform_id = os.getenv('PLATFORM_ORGANIZATION_ID', '').strip()
                if not platform_id:
                    connection.rollback()
                    return err('Platform organization is not configured; no payment allocation was recorded.', 503)
                coach_credit = (amount * Decimal('0.60')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                org_credit = amount - coach_credit
                cursor.execute("SELECT id FROM users WHERE id=%s AND account_type='organization'", (platform_id,))
                if not cursor.fetchone():
                    connection.rollback()
                    return err('Platform organization is invalid; no payment allocation was recorded.', 503)
                cursor.execute('UPDATE bookings SET coach_share=%s,organization_share=%s WHERE id=%s', (coach_credit, org_credit, booking['id']))
                cursor.execute("UPDATE payments SET provider_payment_id=%s,payment_method=%s,failure_reason=NULL,status='captured',coach_credit=%s,organization_credit=%s WHERE id=%s", (payment_id, gateway_payment.get('method'), coach_credit, org_credit, locked_payment['id']))
                cursor.execute('UPDATE bookings SET reservation_expires_at=NULL WHERE id=%s', (booking['id'],))
                cursor.execute("INSERT INTO coach_ledger(coach_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'60% coach session share')", (booking['coach_id'], booking['id'], locked_payment['id'], coach_credit))
                cursor.execute("INSERT INTO organization_ledger(organization_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'40% platform share from coaching')", (int(platform_id), booking['id'], locked_payment['id'], org_credit))
                notify_user = booking['coach_id']
            else:
                cursor.execute("UPDATE payments SET provider_payment_id=%s,payment_method=%s,failure_reason=NULL,status='captured',coach_credit=0,organization_credit=%s WHERE id=%s", (payment_id, gateway_payment.get('method'), amount, locked_payment['id']))
                cursor.execute('UPDATE bookings SET reservation_expires_at=NULL WHERE id=%s', (booking['id'],))
                cursor.execute("INSERT INTO organization_ledger(organization_id,booking_id,payment_id,entry_type,amount,memo) VALUES(%s,%s,%s,'credit',%s,'100% venue slot payment')", (booking['organization_id'], booking['id'], locked_payment['id'], amount))
                notify_user = booking['organization_id']
        connection.commit()
    except pymysql.err.IntegrityError:
        connection.rollback()
        return err('This payment has already been recorded.', 409)
    except Exception:
        connection.rollback()
        logger.exception('Payment ledger allocation failed.')
        return err('Payment was verified but ledger allocation failed. Contact support before retrying.', 500)
    finally:
        connection.close()
    notify(notify_user, 'Payment recorded', f'Payment for booking {booking["booking_code"]} has been recorded in the Athlora ledger.', 'payment')
    return jsonify(ok=True, alreadyProcessed=False)


@app.post('/api/payments/failure')
@auth_required
@personal_booking_required
def payment_failure():
    data=request.get_json(silent=True) or {}
    order_id=str(data.get('orderId') or '').strip()
    description=str(data.get('description') or 'Payment was not completed.').strip()[:500]
    if not order_id:return err('Payment order reference is required.')
    payment=query('SELECT id,status FROM payments WHERE provider_order_id=%s AND payer_id=%s',(order_id,request.user['id']),one=True)
    if not payment:return err('Payment order not found.',404)
    if payment['status']=='captured':return err('A captured payment cannot be marked failed.',409)
    run("UPDATE payments SET status='failed',failure_reason=%s WHERE id=%s AND status IN ('created','authorized','failed')",(description,payment['id']))
    return jsonify(ok=True,status='failed')


@app.get('/api/weather')
def weather():
    try:
        latitude, longitude = float(request.args['lat']), float(request.args['lon'])
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            return err('Latitude or longitude is outside the valid range.')
        response = requests.get('https://api.open-meteo.com/v1/forecast', params={
            'latitude': latitude, 'longitude': longitude,
            'current': 'temperature_2m,rain,precipitation,weather_code',
            'hourly': 'temperature_2m,precipitation_probability,precipitation,weather_code',
            'forecast_days': 7, 'timezone': 'auto'
        }, timeout=12)
        response.raise_for_status()
        return jsonify(response.json())
    except Exception:
        logger.exception('Weather lookup failed.')
        return err('Weather forecast is temporarily unavailable.', 502)

@app.get('/api/reverse-geocode')
def reverse_geocode():
    try:
        latitude, longitude = float(request.args['lat']), float(request.args['lon'])
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            return err('Latitude or longitude is outside the valid range.')
        response = requests.get('https://nominatim.openstreetmap.org/reverse', params={
            'lat': latitude, 'lon': longitude, 'format': 'jsonv2'
        }, headers={'User-Agent': os.getenv('GEOCODING_USER_AGENT', 'Athlora-ActivityDiscovery/1.0')}, timeout=12)
        response.raise_for_status()
        return jsonify(response.json())
    except Exception:
        logger.exception('Reverse geocoding failed.')
        return err('Reverse place lookup is temporarily unavailable.', 502)

@app.get('/api/geocode')
def geocode():
    query_text = request.args.get('q', '').strip()
    if not query_text:
        return jsonify([])
    if len(query_text) > 200:
        return err('Place search must be 200 characters or fewer.')
    try:
        response = requests.get('https://nominatim.openstreetmap.org/search', params={
            'q': query_text, 'format': 'jsonv2', 'limit': 6
        }, headers={'User-Agent': os.getenv('GEOCODING_USER_AGENT', 'Athlora-ActivityDiscovery/1.0')}, timeout=12)
        response.raise_for_status()
        return jsonify(response.json())
    except Exception:
        logger.exception('Geocoding failed.')
        return err('Place search is temporarily unavailable.', 502)


@app.get('/api/esports/leaderboard')
@auth_required
def leaderboard():
    game=request.args.get('game','').strip()
    where='WHERE e.public_opt_in=1'
    args=[]
    if game:
        where+=' AND e.game=%s';args.append(game)
    rows=query(f"SELECT e.player_tag,e.gamer_tag,e.game,e.rating,e.wins,e.losses,u.full_name,u.avatar_url FROM esports_profiles e JOIN users u ON u.id=e.user_id {where} ORDER BY e.game,e.rating DESC LIMIT 200",tuple(args))
    for row in rows:
        games=row.get('game') or ''
        row['win_rate']=round((int(row['wins'])/(int(row['wins'])+int(row['losses'])))*100,1) if int(row['wins'])+int(row['losses']) else 0
    return jsonify(rows)

@app.get('/api/esports/players')
@auth_required
def esports_players():
    q=request.args.get('q','').strip()[:80]
    like='%'+q+'%'
    rows=query("SELECT e.player_tag,e.gamer_tag,e.game,e.rating,e.wins,e.losses,u.full_name,u.avatar_url FROM esports_profiles e JOIN users u ON u.id=e.user_id WHERE e.public_opt_in=1 AND (e.player_tag LIKE %s OR e.gamer_tag LIKE %s OR u.full_name LIKE %s) ORDER BY e.rating DESC LIMIT 100",(like,like,like))
    return jsonify(rows)

@app.put('/api/esports/profile')
@auth_required
def esports_profile():
    d=request.get_json(silent=True) or {}
    gamer_tag=str(d.get('gamerTag') or '').strip()[:80]
    game=str(d.get('game') or '').strip()[:100]
    requested=str(d.get('playerTag') or '').strip()
    public_opt_in=bool(d.get('publicOptIn',True))
    if not game:return err('Choose your primary game.')
    if requested:
        if not re.fullmatch(r'[A-Za-z0-9_.-]{3,24}#[0-9A-Za-z]{3,6}',requested):return err('Player Tag must look like PlayerName#4821 (3–24 name characters and 3–6 tag characters).')
        tag=requested
    else:
        base=re.sub(r'[^A-Za-z0-9_.-]','',gamer_tag.split('#')[0] or request.user['full_name'].split()[0])[:20] or 'Player'
        tag=f"{base}#{uuid.uuid4().hex[:4].upper()}"
    existing=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s',(tag,),one=True)
    if existing and int(existing['user_id'])!=int(request.user['id']):return err('That Athlora Player Tag is already taken.',409)
    run('INSERT INTO esports_profiles(user_id,player_tag,gamer_tag,game,public_opt_in) VALUES(%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE player_tag=VALUES(player_tag),gamer_tag=VALUES(gamer_tag),game=VALUES(game),public_opt_in=VALUES(public_opt_in)',(request.user['id'],tag,gamer_tag or tag,game,public_opt_in))
    return jsonify(ok=True,playerTag=tag)

@app.get('/api/esports/friends')
@auth_required
def esports_friends():
    uid=request.user['id']
    rows=query("SELECT IF(f.user_one=%s,f.user_two,f.user_one) user_id,IF(f.user_one=%s,u2.full_name,u1.full_name) full_name,IF(f.user_one=%s,u2.avatar_url,u1.avatar_url) avatar_url,IF(f.user_one=%s,e2.player_tag,e1.player_tag) player_tag,IF(f.user_one=%s,e2.game,e1.game) game FROM friendships f JOIN users u1 ON u1.id=f.user_one JOIN users u2 ON u2.id=f.user_two LEFT JOIN esports_profiles e1 ON e1.user_id=u1.id LEFT JOIN esports_profiles e2 ON e2.user_id=u2.id WHERE f.user_one=%s OR f.user_two=%s ORDER BY full_name",(uid,uid,uid,uid,uid,uid,uid))
    return jsonify(rows)

@app.get('/api/esports/friend-requests')
@auth_required
def esports_friend_requests():
    uid=request.user['id']
    return jsonify(query("SELECT r.id,r.status,r.created_at,r.requester_id,r.requested_id,a.full_name requester_name,ea.player_tag requester_tag,b.full_name requested_name,eb.player_tag requested_tag FROM friend_requests r JOIN users a ON a.id=r.requester_id JOIN users b ON b.id=r.requested_id LEFT JOIN esports_profiles ea ON ea.user_id=a.id LEFT JOIN esports_profiles eb ON eb.user_id=b.id WHERE (r.requester_id=%s OR r.requested_id=%s) AND r.status='pending' ORDER BY r.created_at DESC",(uid,uid)))

@app.post('/api/esports/friend-requests')
@auth_required
def send_friend_request():
    d=request.get_json(silent=True) or {};tag=str(d.get('playerTag') or '').strip();uid=request.user['id']
    target=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s AND public_opt_in=1',(tag,),one=True)
    if not target:return err('No discoverable player has that Athlora Player Tag.',404)
    other=int(target['user_id'])
    if other==uid:return err('You cannot send a friend request to yourself.')
    a,b=sorted((uid,other))
    if query('SELECT user_one FROM friendships WHERE user_one=%s AND user_two=%s',(a,b),one=True):return err('You are already friends.',409)
    reverse=query("SELECT id,requester_id,requested_id,status FROM friend_requests WHERE (requester_id=%s AND requested_id=%s) OR (requester_id=%s AND requested_id=%s)",(uid,other,other,uid),one=True)
    if reverse and reverse['status']=='pending' and int(reverse['requested_id'])==uid:
        # Treat the second request as acceptance of the pending reciprocal request.
        connection=db()
        try:
            with connection.cursor() as cursor:
                cursor.execute("UPDATE friend_requests SET status='accepted' WHERE id=%s AND status='pending'",(reverse['id'],))
                cursor.execute('INSERT IGNORE INTO friendships(user_one,user_two) VALUES(%s,%s)',(a,b))
                cursor.execute('INSERT IGNORE INTO conversations(user_one,user_two) VALUES(%s,%s)',(a,b))
            connection.commit()
        except:
            connection.rollback();raise
        finally:connection.close()
        return jsonify(ok=True,accepted=True),200
    if reverse and reverse['status']=='pending':return err('A friend request is already waiting for this player.',409)
    run("INSERT INTO friend_requests(requester_id,requested_id,status) VALUES(%s,%s,'pending') ON DUPLICATE KEY UPDATE status='pending',created_at=CURRENT_TIMESTAMP",(uid,other))
    notify(other,'New friend request',f"{request.user['full_name']} sent you a friend request.",'friend')
    return jsonify(ok=True),201

@app.patch('/api/esports/friend-requests/<int:request_id>')
@auth_required
def decide_friend_request(request_id):
    d=request.get_json(silent=True) or {};action=d.get('action')
    row=query('SELECT * FROM friend_requests WHERE id=%s',(request_id,),one=True)
    if not row or int(row['requested_id'])!=int(request.user['id']) or row['status']!='pending':return err('Friend request not found or already handled.',404)
    if action not in ('accept','decline'):return err('Choose accept or decline.')
    connection=db();a,b=sorted((int(row['requester_id']),int(row['requested_id'])))
    try:
        with connection.cursor() as cursor:
            cursor.execute("UPDATE friend_requests SET status=%s WHERE id=%s AND status='pending'",('accepted' if action=='accept' else 'declined',request_id))
            if action=='accept':
                cursor.execute('INSERT IGNORE INTO friendships(user_one,user_two) VALUES(%s,%s)',(a,b))
                cursor.execute('INSERT IGNORE INTO conversations(user_one,user_two) VALUES(%s,%s)',(a,b))
        connection.commit()
    except:
        connection.rollback();raise
    finally:connection.close()
    if action=='accept':notify(row['requester_id'],'Friend request accepted',f"{request.user['full_name']} accepted your request. You can now chat.",'friend')
    return jsonify(ok=True,status=action)

@app.delete('/api/esports/friends/<path:player_tag>')
@auth_required
def remove_esports_friend(player_tag):
    target=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s',(player_tag,),one=True)
    if not target:return err('Friend not found.',404)
    a,b=sorted((int(request.user['id']),int(target['user_id'])))
    run('DELETE FROM friendships WHERE user_one=%s AND user_two=%s',(a,b))
    return jsonify(ok=True)

@app.get('/api/esports/challenges')
@auth_required
def challenges():
    uid=request.user['id']
    return jsonify(query("SELECT c.*,a.full_name challenger_name,ea.player_tag challenger_tag,b.full_name opponent_name,eb.player_tag opponent_tag,er.player_tag winner_tag FROM esports_challenges c JOIN users a ON a.id=c.challenger_id JOIN users b ON b.id=c.opponent_id LEFT JOIN esports_profiles ea ON ea.user_id=a.id LEFT JOIN esports_profiles eb ON eb.user_id=b.id LEFT JOIN esports_profiles er ON er.user_id=c.winner_id WHERE c.challenger_id=%s OR c.opponent_id=%s ORDER BY c.created_at DESC",(uid,uid)))

@app.post('/api/esports/challenges')
@auth_required
def send_challenge():
    d=request.get_json(silent=True) or {};tag=str(d.get('opponentTag') or '').strip();game=str(d.get('game') or '').strip()[:100]
    opponent=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s AND public_opt_in=1',(tag,),one=True)
    if not opponent:return err('Choose a discoverable player using their Athlora Player Tag.',404)
    op=int(opponent['user_id'])
    if op==int(request.user['id']):return err('You cannot challenge yourself.')
    if not game:return err('Choose a game for this challenge.')
    fmt=str(d.get('matchFormat') or '1v1').lower();kind=str(d.get('matchType') or 'casual').lower()
    if fmt not in ('1v1','2v2','5v5'):return err('Unsupported match format.')
    if kind not in ('casual','ranked','tournament'):return err('Choose Casual, Ranked or Tournament.')
    scheduled=None
    if d.get('scheduledAt'):
        try:scheduled=dt(d['scheduledAt'])
        except Exception:return err('Choose a valid match date and time.')
    note=str(d.get('note') or '').strip()[:500]
    cid=run('INSERT INTO esports_challenges(challenger_id,opponent_id,game,match_format,match_type,scheduled_at,challenge_note) VALUES(%s,%s,%s,%s,%s,%s,%s)',(request.user['id'],op,game,fmt,kind,scheduled,note))
    notify(op,'Esports challenge',f"{request.user['full_name']} challenged you to {game} ({fmt}, {kind}).",'esports')
    return jsonify(id=cid),201

@app.patch('/api/esports/challenges/<int:cid>')
@auth_required
def challenge_action(cid):
    d=request.get_json(silent=True) or {};c=query('SELECT * FROM esports_challenges WHERE id=%s',(cid,),one=True)
    if not c or int(request.user['id']) not in (int(c['challenger_id']),int(c['opponent_id'])):return err('Challenge not found.',404)
    act=d.get('action')
    if act in ('accept','decline') and int(request.user['id'])==int(c['opponent_id']) and c['status']=='pending':
        run('UPDATE esports_challenges SET status=%s WHERE id=%s',('accepted' if act=='accept' else 'declined',cid))
        notify(c['challenger_id'],'Challenge '+act,f"Your challenge was {act}ed.",'esports')
    elif act=='report' and c['status']=='accepted' and d.get('winnerTag'):
        winner=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s',(d['winnerTag'],),one=True)
        if not winner or int(winner['user_id']) not in (int(c['challenger_id']),int(c['opponent_id'])):return err('Winner must be one of the two challenged players.')
        if c['result_reported_by'] is not None:return err('A result has already been reported.',409)
        run("UPDATE esports_challenges SET status='reported',winner_id=%s,result_reported_by=%s WHERE id=%s AND status='accepted'",(winner['user_id'],request.user['id'],cid))
        notify(c['opponent_id'] if int(request.user['id'])==int(c['challenger_id']) else c['challenger_id'],'Match result reported','Review and confirm or dispute the reported result.','esports')
    elif act=='confirm' and c['status']=='reported' and int(request.user['id'])!=int(c['result_reported_by']):
        connection=db()
        try:
            with connection.cursor() as cursor:
                cursor.execute("UPDATE esports_challenges SET status='confirmed' WHERE id=%s AND status='reported'",(cid,))
                winner=int(c['winner_id']);loser=int(c['opponent_id']) if winner==int(c['challenger_id']) else int(c['challenger_id'])
                for uid,win in ((winner,1),(loser,0)):
                    cursor.execute('UPDATE esports_profiles SET rating=GREATEST(0,rating+%s),wins=wins+%s,losses=losses+%s WHERE user_id=%s',(25 if win else -25,win,1-win,uid))
            connection.commit()
        except:
            connection.rollback();raise
        finally:connection.close()
    elif act=='dispute' and c['status']=='reported' and int(request.user['id'])!=int(c['result_reported_by']):
        run("UPDATE esports_challenges SET status='disputed' WHERE id=%s AND status='reported'",(cid,))
    else:return err('This action is not allowed for the current challenge state.',409)
    return jsonify(ok=True)

@app.get('/api/esports/games')
def game_search():
    q=request.args.get('q','');cid=os.getenv('TWITCH_CLIENT_ID');sec=os.getenv('TWITCH_CLIENT_SECRET')
    if not cid or not sec:return jsonify([])
    try:
        token_response = requests.post('https://id.twitch.tv/oauth2/token', params={'client_id': cid, 'client_secret': sec, 'grant_type': 'client_credentials'}, timeout=10)
        token_response.raise_for_status()
        token = token_response.json()['access_token']
        safe_query = q.replace('\\', ' ').replace('"', ' ').replace(';', ' ').replace('\n', ' ').strip()[:100]
        if not safe_query:
            return jsonify([])
        response = requests.post('https://api.igdb.com/v4/games', headers={'Client-ID': cid, 'Authorization': 'Bearer ' + token}, data=f'search "{safe_query}"; fields name,cover.url,genres.name; limit 12;', timeout=12)
        response.raise_for_status()
        return jsonify(response.json())
    except Exception:
        logger.exception('IGDB game catalogue request failed.')
        return err('IGDB game catalogue is unavailable. Check Twitch credentials and API access.', 502)
@app.get('/api/sports/teams')
def sports_team_search():
    """Search football clubs through TheSportsDB."""
    team_name = request.args.get('q', '').strip()
    if not team_name:
        return err('Enter a football club name to search.')
    if len(team_name) > 80:
        return err('Club search must be 80 characters or fewer.')
    try:
        response = requests.get(
            'https://www.thesportsdb.com/api/v1/json/123/searchteams.php',
            params={'t': team_name},
            timeout=12
        )
        response.raise_for_status()
        data = response.json()
        return jsonify({'teams': data.get('teams') or []})
    except requests.RequestException:
        logger.exception('TheSportsDB team search failed.')
        return err('Football club search is temporarily unavailable. Please try again.', 502)


@app.get('/api/sports/football')
def football():
    """Return upcoming fixtures and recent results for a TheSportsDB team ID."""
    team_id = request.args.get('teamId', '').strip()
    if not team_id or not team_id.isdigit():
        return err('Choose a football club first so Athlora can load its matches.')
    try:
        base = 'https://www.thesportsdb.com/api/v1/json/123'
        upcoming_response = requests.get(
            f'{base}/eventsnext.php',
            params={'id': team_id},
            timeout=12
        )
        upcoming_response.raise_for_status()
        previous_response = requests.get(
            f'{base}/eventslast.php',
            params={'id': team_id},
            timeout=12
        )
        previous_response.raise_for_status()
        upcoming_data = upcoming_response.json()
        previous_data = previous_response.json()
        return jsonify({
            'teamId': team_id,
            'upcoming': upcoming_data.get('events') or [],
            'previous': previous_data.get('results') or []
        })
    except requests.RequestException:
        logger.exception('TheSportsDB football fixtures lookup failed.')
        return err('Football match information is temporarily unavailable. Please try again.', 502)


def is_friend(user_a,user_b):
    a,b=sorted((int(user_a),int(user_b)))
    return bool(query('SELECT user_one FROM friendships WHERE user_one=%s AND user_two=%s',(a,b),one=True))

def is_coaching_contact(user_a,user_b):
    return bool(query("SELECT id FROM bookings WHERE booking_type='coaching' AND status IN ('accepted','completed') AND ((coach_id=%s AND trainee_id=%s) OR (coach_id=%s AND trainee_id=%s)) LIMIT 1",(user_a,user_b,user_b,user_a),one=True))

def is_chat_allowed(user_a,user_b):
    # Esports chat requires an accepted friendship. Coach/trainee service chat is
    # available only when the pair shares an accepted or completed coaching booking.
    return is_friend(user_a,user_b) or is_coaching_contact(user_a,user_b)

@app.get('/api/conversations')
@auth_required
def conversations():
    uid=request.user['id']
    return jsonify(query("SELECT c.id,IF(c.user_one=%s,u2.full_name,u1.full_name) other_name,IF(c.user_one=%s,e2.player_tag,e1.player_tag) player_tag,(SELECT body FROM messages WHERE conversation_id=c.id ORDER BY created_at DESC LIMIT 1) last_message FROM conversations c JOIN users u1 ON u1.id=c.user_one JOIN users u2 ON u2.id=c.user_two LEFT JOIN esports_profiles e1 ON e1.user_id=u1.id LEFT JOIN esports_profiles e2 ON e2.user_id=u2.id WHERE (c.user_one=%s OR c.user_two=%s) AND (EXISTS(SELECT 1 FROM friendships f WHERE f.user_one=LEAST(c.user_one,c.user_two) AND f.user_two=GREATEST(c.user_one,c.user_two)) OR EXISTS(SELECT 1 FROM bookings b WHERE b.booking_type='coaching' AND b.status IN ('accepted','completed') AND ((b.coach_id=c.user_one AND b.trainee_id=c.user_two) OR (b.coach_id=c.user_two AND b.trainee_id=c.user_one)))) ORDER BY c.created_at DESC",(uid,uid,uid,uid)))

@app.post('/api/conversations')
@auth_required
def new_conversation():
    data=request.get_json(silent=True) or {};uid=int(request.user['id'])
    if data.get('bookingId'):
        booking=query("SELECT id,trainee_id,coach_id,status,booking_type FROM bookings WHERE id=%s",(data.get('bookingId'),),one=True)
        if not booking or booking['booking_type']!='coaching' or booking['status'] not in ('accepted','completed') or uid not in (int(booking['trainee_id']),int(booking['coach_id'])):
            return err('Coaching chat is available only to the trainee and coach on an accepted session.',403)
        target=int(booking['coach_id'] if uid==int(booking['trainee_id']) else booking['trainee_id'])
    else:
        tag=str(data.get('playerTag') or '').strip()
        other=query('SELECT user_id FROM esports_profiles WHERE player_tag=%s AND public_opt_in=1',(tag,),one=True)
        if not other:return err('Player not found.',404)
        target=int(other['user_id'])
        if target==uid or not is_friend(uid,target):return err('Esports chat is unlocked only after the player accepts your friend request.',403)
    a,b=sorted((uid,target));run('INSERT IGNORE INTO conversations(user_one,user_two) VALUES(%s,%s)',(a,b));return jsonify(query('SELECT id FROM conversations WHERE user_one=%s AND user_two=%s',(a,b),one=True))

def conversation_auth(cid):
    c=query('SELECT * FROM conversations WHERE id=%s AND (user_one=%s OR user_two=%s)',(cid,request.user['id'],request.user['id']),one=True)
    if not c:return None
    other=c['user_two'] if int(c['user_one'])==int(request.user['id']) else c['user_one']
    return c if is_chat_allowed(request.user['id'],other) else None

@app.get('/api/conversations/<int:cid>/messages')
@auth_required
def read_messages(cid):
    if not conversation_auth(cid):return err('Chat is available only to accepted friends.',403)
    return jsonify(query('SELECT m.*,u.full_name sender_name FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.conversation_id=%s ORDER BY m.created_at',(cid,)))

@app.post('/api/conversations/<int:cid>/messages')
@auth_required
def send_message(cid):
    if not conversation_auth(cid):return err('Chat is available only to accepted friends.',403)
    body=str((request.get_json(silent=True) or {}).get('body') or '').strip()
    if not body or len(body)>4000:return err('Message must be 1–4000 characters.')
    mid=run('INSERT INTO messages(conversation_id,sender_id,body) VALUES(%s,%s,%s)',(cid,request.user['id'],body));return jsonify(id=mid),201

@app.get('/api/integrations/status')
def integration_status():
    return jsonify({
        'maps': {'provider': 'OpenStreetMap + Leaflet', 'configured': True},
        'placeSearch': {'provider': 'Nominatim', 'configured': True},
        'weather': {'provider': 'Open-Meteo', 'configured': True},
        'payments': {'provider': 'Razorpay', 'configured': bool(os.getenv('RAZORPAY_KEY_ID') and os.getenv('RAZORPAY_KEY_SECRET'))},
        'sports': {'provider': 'API-Sports / football-data.org', 'configured': bool(os.getenv('API_SPORTS_KEY') or os.getenv('FOOTBALL_DATA_TOKEN'))},
        'esportsCatalogue': {'provider': 'Twitch OAuth + IGDB', 'configured': bool(os.getenv('TWITCH_CLIENT_ID') and os.getenv('TWITCH_CLIENT_SECRET'))},
        'email': {'provider': 'Resend', 'configured': bool(os.getenv('RESEND_API_KEY'))},
        'imageStorage': {'provider': 'Supabase Storage', 'configured': bool(os.getenv('SUPABASE_URL') and os.getenv('SUPABASE_SERVICE_ROLE_KEY') and os.getenv('SUPABASE_STORAGE_BUCKET'))},
        'errorMonitoring': {'provider': 'Sentry', 'configured': bool(os.getenv('SENTRY_DSN'))}
    })

@app.post('/api/media/upload')
@auth_required
def media_upload():
    data = request.get_json(silent=True) or {}
    bucket, url, key = os.getenv('SUPABASE_STORAGE_BUCKET'), os.getenv('SUPABASE_URL'), os.getenv('SUPABASE_SERVICE_ROLE_KEY')
    if not (bucket and url and key):
        return err('Supabase Storage is not configured. Add SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and SUPABASE_STORAGE_BUCKET.', 503)
    content_type = data.get('contentType', 'application/octet-stream')
    if content_type not in ('image/jpeg', 'image/png', 'image/webp'):
        return err('Only JPEG, PNG and WebP image uploads are supported.')
    try:
        encoded = data.get('base64', '')
        if not encoded or len(encoded) > 11_000_000:
            return err('Image is empty or exceeds the upload size limit.')
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 8 * 1024 * 1024:
            return err('Each image must be 8 MB or smaller.')
        filename = re.sub(r'[^a-zA-Z0-9._-]', '_', data.get('fileName', 'upload.bin'))[:120]
        path = f'athlora/{request.user["id"]}/{uuid.uuid4().hex}-{filename}'
        response = requests.post(f'{url.rstrip("/")}/storage/v1/object/{bucket}/{path}',
            headers={'Authorization': 'Bearer ' + key, 'apikey': key, 'Content-Type': content_type, 'x-upsert': 'false'}, data=raw, timeout=25)
        response.raise_for_status()
        return jsonify(publicUrl=f'{url.rstrip("/")}/storage/v1/object/public/{bucket}/{path}')
    except Exception:
        logger.exception('Supabase upload failed.')
        return err('Image upload failed. Confirm your bucket and Supabase Storage credentials.', 502)


@app.post('/api/contact')
def contact():
    d=request.get_json(silent=True) or {};key=os.getenv('RESEND_API_KEY')
    if not key:return err('Email service is not configured.',503)
    name=str(d.get('name') or '').strip();email=str(d.get('email') or '').strip();message=str(d.get('message') or '').strip()
    if not name or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) or not message or len(message)>5000:return err('Enter your name, valid email and a message up to 5,000 characters.')
    try:
        response=requests.post('https://api.resend.com/emails',headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},json={'from':os.getenv('EMAIL_FROM','Athlora <onboarding@resend.dev>'),'to':[os.getenv('SUPPORT_EMAIL','support@example.com')],'subject':'Athlora contact form','text':f"From: {name} <{email}>\n\n{message}"},timeout=15);response.raise_for_status();return jsonify(ok=True)
    except Exception:
        logger.exception('Contact email could not be sent.')
        return err('Could not send message. Check the Resend configuration.',502)

@app.errorhandler(404)
def not_found(error):
    if request.path.startswith('/api/'):
        return err('API route not found.', 404)
    return error

@app.errorhandler(413)
def payload_too_large(error):
    return err('Request is too large. Keep uploaded images at 8 MB or smaller.', 413)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '5000')), debug=os.getenv('FLASK_DEBUG') == '1')

