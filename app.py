#!/usr/bin/env python3
"""
Algo Trade Backend API
Flask application for trading platform
"""

from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import requests
import json
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone, time as dtime

# India Standard Time (UTC+5:30)
IST = timezone(timedelta(hours=5, minutes=30))
import jwt

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)
CORS(app)

# Configuration
db_user = os.getenv('DB_USER')
db_password = os.getenv('DB_PASSWORD')
db_host = os.getenv('DB_HOST')
db_name = os.getenv('DB_NAME')

if all([db_user, db_password, db_host, db_name]):
    app.config['SQLALCHEMY_DATABASE_URI'] = (
        f"mysql+pymysql://{db_user}:{db_password}@{db_host}/{db_name}"
    )
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key')
app.config['JWT_EXPIRATION_DELTA'] = timedelta(hours=24)

# Initialize database
try:
    db = SQLAlchemy(app)
except Exception as e:
    print(f"⚠️  Database initialization error: {e}")
    db = SQLAlchemy()
    db.init_app(app)

# Dhan API Configuration
DHAN_CLIENT_ID = os.getenv('DHAN_CLIENT_ID')
DHAN_ACCESS_TOKEN = os.getenv('DHAN_ACCESS_TOKEN')
DHAN_API_KEY = os.getenv('DHAN_API_KEY')
DHAN_API_SECRET = os.getenv('DHAN_API_SECRET')

# Always use the official Dhan v2 API base (the SDK uses this exact URL)
DHAN_API_BASE = 'https://api.dhan.co/v2'

print(f"✅ Loaded Dhan API Key: {DHAN_API_KEY[:10] if DHAN_API_KEY else 'NOT SET'}")


def get_dhan_credentials():
    """Resolve Dhan access-token and client-id from request headers or env."""
    token = request.headers.get('X-Dhan-Token') or DHAN_ACCESS_TOKEN
    client_id = request.headers.get('X-Dhan-Client-Id') or DHAN_CLIENT_ID
    return token, client_id


def dhan_headers(token, client_id=None):
    """Build the header dict Dhan expects. client-id is required on most endpoints."""
    headers = {
        'access-token': token,
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }
    if client_id:
        headers['client-id'] = client_id
    return headers

# Symbol -> (securityId, exchangeSegment, instrument) for Dhan chart APIs
SYMBOL_SECURITY_MAP = {
    'NIFTY 50':   {'securityId': '13', 'exchangeSegment': 'IDX_I', 'instrument': 'INDEX'},
    'BANKNIFTY':  {'securityId': '25', 'exchangeSegment': 'IDX_I', 'instrument': 'INDEX'},
    'FINNIFTY':   {'securityId': '27', 'exchangeSegment': 'IDX_I', 'instrument': 'INDEX'},
    'SENSEX':     {'securityId': '51', 'exchangeSegment': 'IDX_I', 'instrument': 'INDEX'},
    # GIFT NIFTY trades on NSE IX (GIFT City). Mapped to the NIFTY futures contract.
    'GIFT NIFTY': {'securityId': '13', 'exchangeSegment': 'IDX_I', 'instrument': 'INDEX'},
}

# Market session hours in IST (Mon-Fri). GIFT NIFTY opens 06:30, NSE indices 09:15.
MARKET_HOURS = {
    'GIFT NIFTY': (dtime(6, 30), dtime(23, 55)),
}
DEFAULT_HOURS = (dtime(9, 15), dtime(15, 30))


def market_session_timestamps(symbol, interval, days, needed):
    """Return up to `needed` UTC-naive datetimes that fall inside real
    market sessions (Mon-Fri, IST hours) for the given symbol/interval."""
    step = {'5m': 5, '10m': 10, '15m': 15, '30m': 30, '1h': 60, '1d': 1440}.get(interval, 5)
    open_t, close_t = MARKET_HOURS.get(symbol, DEFAULT_HOURS)

    now_ist = datetime.now(IST).replace(tzinfo=None)
    slots = []
    d = 0
    # scan back day-by-day until we have enough slots
    while len(slots) < needed and d < days * 3 + 10:
        day = (now_ist - timedelta(days=d)).date()
        if day.weekday() < 5:  # Mon-Fri only
            if interval == '1d':
                slots.append(datetime.combine(day, close_t))
            else:
                t = datetime.combine(day, open_t)
                end = datetime.combine(day, close_t)
                while t <= end:
                    if t <= now_ist:
                        slots.append(t)
                    t += timedelta(minutes=step)
        d += 1

    slots = sorted(slots)[-needed:]
    # IST naive -> UTC naive for storage
    return [s - timedelta(hours=5, minutes=30) for s in slots]

# ============== Database Models ==============

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    api_key = db.Column(db.String(255), unique=True)
    balance = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='active')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = db.Column(db.DateTime)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'balance': self.balance,
            'status': self.status,
            'created_at': self.created_at.isoformat()
        }


class MarketData(db.Model):
    __tablename__ = 'market_data'

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(50), nullable=False, index=True)
    interval = db.Column(db.String(10), nullable=False, index=True)  # 5m, 10m, 15m, 30m, 1h, 1d
    open_price = db.Column(db.Float, nullable=False)
    high_price = db.Column(db.Float, nullable=False)
    low_price = db.Column(db.Float, nullable=False)
    close_price = db.Column(db.Float, nullable=False)
    volume = db.Column(db.BigInteger, nullable=False)
    timestamp = db.Column(db.DateTime, nullable=False, index=True)  # When candle is from
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    exchange = db.Column(db.String(20), default='NSE')

    __table_args__ = (
        db.Index('idx_symbol_interval_timestamp', 'symbol', 'interval', 'timestamp', unique=True),
    )

    def to_dict(self):
        return {
            'id': self.id,
            'symbol': self.symbol,
            'interval': self.interval,
            'open': self.open_price,
            'high': self.high_price,
            'low': self.low_price,
            'close': self.close_price,
            'volume': self.volume,
            # Stored as UTC-naive; mark as UTC so the browser renders IST correctly
            'timestamp': self.timestamp.replace(tzinfo=timezone.utc).isoformat(),
            'exchange': self.exchange
        }


# ============== Market Data Functions ==============

def clean_old_market_data():
    """Remove market data older than 45 days (keeps a full month + buffer)"""
    cutoff_date = datetime.utcnow() - timedelta(days=45)
    try:
        MarketData.query.filter(MarketData.timestamp < cutoff_date).delete()
        db.session.commit()
        print(f"✅ Cleaned market data before {cutoff_date}")
    except Exception as e:
        print(f"⚠️  Error cleaning old data: {e}")
        db.session.rollback()

def fetch_dhan_candledata(symbol, interval, days=15):
    """Fetch candlestick data from Dhan v2 chart API.

    Returns (candles, error) where candles is a list of
    [epoch_seconds, open, high, low, close, volume].
    """
    token, client_id = get_dhan_credentials()
    if not token:
        return None, "Dhan token not configured"

    instrument = SYMBOL_SECURITY_MAP.get(symbol)
    if not instrument:
        return None, f"Unknown symbol: {symbol}"

    headers = dhan_headers(token, client_id)
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days)
    from_date = start_date.strftime('%Y-%m-%d')
    to_date = end_date.strftime('%Y-%m-%d')

    # Daily uses /charts/historical; intraday uses /charts/intraday with minute interval
    interval_minutes = {'5m': 5, '10m': 15, '15m': 15, '30m': 25, '1h': 60}

    try:
        if interval == '1d':
            url = f"{DHAN_API_BASE}/charts/historical"
            payload = {
                'securityId': instrument['securityId'],
                'exchangeSegment': instrument['exchangeSegment'],
                'instrument': instrument['instrument'],
                'expiryCode': 0,
                'oi': False,
                'fromDate': from_date,
                'toDate': to_date,
            }
        else:
            url = f"{DHAN_API_BASE}/charts/intraday"
            payload = {
                'securityId': instrument['securityId'],
                'exchangeSegment': instrument['exchangeSegment'],
                'instrument': instrument['instrument'],
                'interval': interval_minutes.get(interval, 5),
                'oi': False,
                'fromDate': from_date,
                'toDate': to_date,
            }

        response = requests.post(url, headers=headers, json=payload, timeout=15)
        print(f"Dhan chart {url} -> {response.status_code}: {response.text[:200]}")

        if response.status_code != 200:
            return None, f"Dhan chart API {response.status_code}: {response.text[:200]}"

        data = response.json()
        d = data.get('data', data) if isinstance(data, dict) else {}

        # Dhan returns parallel arrays: open, high, low, close, volume, timestamp
        opens = d.get('open', [])
        highs = d.get('high', [])
        lows = d.get('low', [])
        closes = d.get('close', [])
        volumes = d.get('volume', [])
        timestamps = d.get('timestamp', [])

        if not timestamps:
            return None, "Dhan returned no candles"

        candles = []
        for i in range(len(timestamps)):
            candles.append([
                int(timestamps[i]),
                float(opens[i]),
                float(highs[i]),
                float(lows[i]),
                float(closes[i]),
                int(volumes[i]) if i < len(volumes) else 0,
            ])
        return candles, None

    except Exception as e:
        import traceback
        traceback.print_exc()
        return None, str(e)

def store_market_data(symbol, interval, candles, replace=True):
    """Store candlestick data. If replace=True, wipe existing rows for this
    symbol+interval first so live and sample data never mix."""
    if not candles:
        return 0

    added_count = 0
    try:
        if replace:
            MarketData.query.filter_by(symbol=symbol, interval=interval).delete()
            db.session.flush()

        for candle in candles:
            # candle format: [timestamp, open, high, low, close, volume]
            if len(candle) < 6:
                continue

            market_data = MarketData(
                symbol=symbol,
                interval=interval,
                open_price=float(candle[1]),
                high_price=float(candle[2]),
                low_price=float(candle[3]),
                close_price=float(candle[4]),
                volume=int(candle[5]),
                timestamp=datetime.fromtimestamp(candle[0]),
                exchange='NSE'
            )

            db.session.merge(market_data)
            added_count += 1

        db.session.commit()
        print(f"✅ Stored {added_count} candles for {symbol} ({interval}) replace={replace}")
    except Exception as e:
        print(f"⚠️  Error storing market data: {e}")
        db.session.rollback()

    return added_count


# ============== Authentication ==============

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'message': 'Token is missing!'}), 401
        
        try:
            token = token.split(' ')[1]
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            current_user = User.query.get(data['id'])
        except:
            return jsonify({'message': 'Token is invalid!'}), 401
        
        return f(current_user, *args, **kwargs)
    return decorated


def generate_token(user_id):
    payload = {
        'id': user_id,
        'exp': datetime.utcnow() + app.config['JWT_EXPIRATION_DELTA']
    }
    token = jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')
    return token


# ============== Page Routes ==============

@app.route('/', methods=['GET'])
def index():
    """Redirect to login or dashboard"""
    token = request.args.get('token') or request.cookies.get('token')
    if token:
        return redirect('/dashboard')
    return redirect('/login')


@app.route('/login', methods=['GET'])
def login_page():
    """Serve login page"""
    return render_template('login.html')


@app.route('/dashboard', methods=['GET'])
def dashboard():
    """Serve dashboard page"""
    return render_template('dashboard.html')


# ============== API Routes ==============

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint"""
    db_configured = all([os.getenv('DB_USER'), os.getenv('DB_PASSWORD'), os.getenv('DB_HOST'), os.getenv('DB_NAME')])
    return jsonify({
        'status': 'OK',
        'timestamp': datetime.utcnow().isoformat(),
        'service': 'Algo Trade API',
        'database': 'configured' if db_configured else 'using in-memory SQLite',
        'dhan_configured': bool(os.getenv('DHAN_API_KEY'))
    }), 200


# Auth Routes
@app.route('/api/auth/register', methods=['POST'])
def register():
    """Register a new user"""
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('email') or not data.get('password'):
        return jsonify({'message': 'Missing required fields'}), 400
    
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'message': 'Username already exists'}), 400
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'message': 'Email already exists'}), 400
    
    user = User(
        username=data['username'],
        email=data['email'],
        balance=data.get('initial_balance', 0)
    )
    user.set_password(data['password'])
    
    db.session.add(user)
    db.session.commit()
    
    return jsonify({
        'message': 'User registered successfully',
        'user': user.to_dict()
    }), 201


@app.route('/api/auth/login', methods=['POST'])
def login():
    """User login"""
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({'message': 'Missing credentials'}), 400
    
    user = User.query.filter_by(username=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({'message': 'Invalid credentials'}), 401
    
    user.last_login = datetime.utcnow()
    db.session.commit()
    
    token = generate_token(user.id)
    
    return jsonify({
        'message': 'Login successful',
        'token': token,
        'user': user.to_dict()
    }), 200


# Market Data Routes
@app.route('/api/market-data', methods=['GET'])
def get_market_data():
    """Get market data for symbol and interval
    Query params: symbol (required), interval (5m, 10m, 15m, 30m, 1h, 1d)
    """
    symbol = request.args.get('symbol')
    interval = request.args.get('interval', '5m')

    if not symbol:
        return jsonify({'message': 'Symbol required'}), 400

    valid_intervals = ['5m', '10m', '15m', '30m', '1h', '1d']
    if interval not in valid_intervals:
        return jsonify({'message': f'Invalid interval. Use: {", ".join(valid_intervals)}'}), 400

    data = MarketData.query.filter_by(symbol=symbol.upper(), interval=interval).order_by(
        MarketData.timestamp.desc()
    ).limit(2000).all()

    if not data:
        return jsonify({
            'symbol': symbol.upper(),
            'interval': interval,
            'data': [],
            'message': 'No data available'
        }), 200

    # Oldest -> newest, dropping flat (0.00% change) junk candles
    rows = []
    for item in reversed(data):
        d = item.to_dict()
        if d['open'] and round((d['close'] - d['open']) / d['open'] * 100, 2) == 0.0:
            continue
        rows.append(d)

    return jsonify({
        'symbol': symbol.upper(),
        'interval': interval,
        'data': rows
    }), 200


@app.route('/api/market-data/fetch', methods=['POST'])
def fetch_market_data():
    """Fetch market data from Dhan API and store in database
    Body: { "symbol": "NIFTY 50", "interval": "5m" }
    """
    data = request.get_json()

    if not data or not data.get('symbol') or not data.get('interval'):
        return jsonify({'message': 'Symbol and interval required'}), 400

    symbol = data['symbol'].upper()
    interval = data['interval']

    valid_intervals = ['5m', '10m', '15m', '30m', '1h', '1d']
    if interval not in valid_intervals:
        return jsonify({'message': f'Invalid interval. Use: {", ".join(valid_intervals)}'}), 400

    # Fetch from Dhan API
    candles, error = fetch_dhan_candledata(symbol, interval, days=15)

    if error:
        return jsonify({'message': error}), 500

    if not candles:
        return jsonify({'message': 'No data received from Dhan API'}), 404

    # Store in database
    count = store_market_data(symbol, interval, candles)

    # Clean up old data
    clean_old_market_data()

    return jsonify({
        'message': f'Fetched and stored {count} candles',
        'symbol': symbol,
        'interval': interval,
        'count': count
    }), 200


@app.route('/api/market-data/list-symbols', methods=['GET'])
def list_symbols():
    """Get list of available symbols in database"""
    try:
        symbols = db.session.query(MarketData.symbol).distinct(MarketData.symbol).all()
        return jsonify({
            'symbols': [s[0] for s in symbols] if symbols else []
        }), 200
    except Exception as e:
        return jsonify({
            'symbols': [],
            'error': str(e)
        }), 200


@app.route('/api/market-data/test-sample', methods=['POST'])
def test_sample_data():
    """Generate and store sample market data for testing
    Body: { "symbol": "NIFTY 50", "interval": "5m", "days": 15 }
    """
    data = request.get_json()
    symbol = data.get('symbol', 'NIFTY 50')
    interval = data.get('interval', '5m')
    days = data.get('days', 15)

    # Generate sample candles (OHLCV data)
    candles = []
    base_price = 20000
    base_time = datetime.utcnow() - timedelta(days=days)

    # Interval mapping to minutes
    interval_minutes = {
        '5m': 5, '10m': 10, '15m': 15, '30m': 30,
        '1h': 60, '1d': 1440
    }
    minutes_per_candle = interval_minutes.get(interval, 5)

    # Generate 100 candles
    for i in range(100):
        candle_time = base_time + timedelta(minutes=i * minutes_per_candle)
        open_price = base_price + (i * 10)
        close_price = open_price + (5 if i % 2 == 0 else -5)
        high_price = max(open_price, close_price) + 2
        low_price = min(open_price, close_price) - 2
        volume = 100000 + (i * 1000)

        candles.append([
            int(candle_time.timestamp()),
            open_price,
            high_price,
            low_price,
            close_price,
            volume
        ])

    # Store in database
    count = store_market_data(symbol, interval, candles)
    clean_old_market_data()

    return jsonify({
        'message': f'Generated and stored {count} sample candles',
        'symbol': symbol,
        'interval': interval,
        'count': count
    }), 200


@app.route('/api/market-data/fetch-live', methods=['POST'])
@token_required
def fetch_live_market_data(current_user):
    """Fetch live market data from Dhan and store
    Body: { "symbol": "NIFTY 50", "interval": "5m", "days": 15 }
    """
    data = request.get_json()
    symbol = data.get('symbol')
    interval = data.get('interval')
    days = data.get('days', 15)

    if not symbol or not interval:
        return jsonify({'message': 'Symbol and interval required'}), 400

    # Try real Dhan API first
    candles, error = fetch_dhan_candledata(symbol, interval, days)

    if error or not candles:
        print(f"Dhan API unavailable ({error}); using simulated data")
        return generate_sample_data(symbol, interval, days)

    # Clean replace so live data never mixes with old/sample rows
    count = store_market_data(symbol, interval, candles, replace=True)

    return jsonify({
        'message': f'Fetched {count} LIVE candles from Dhan',
        'symbol': symbol,
        'interval': interval,
        'count': count,
        'source': 'live'
    }), 200


def generate_sample_data(symbol, interval, days):
    """Generate realistic simulated candles on real market-session timestamps
    (Mon-Fri, correct IST hours) when the live Dhan feed is unavailable."""
    import math

    price_bases = {
        'NIFTY 50': 23400,
        'GIFT NIFTY': 23450,
        'BANKNIFTY': 51000,
        'SENSEX': 76500,
        'FINNIFTY': 23000,
    }
    base_price = price_bases.get(symbol, 23000)

    interval_minutes = {'5m': 5, '10m': 10, '15m': 15, '30m': 30, '1h': 60, '1d': 1440}
    step = interval_minutes.get(interval, 5)

    # How many candles to target across the requested window
    if interval == '1d':
        needed = min(days, 60)
    else:
        per_day = ((23 * 60) if symbol == 'GIFT NIFTY' else (6 * 60 + 15)) / step
        needed = min(int(days * per_day), 1500)
    if needed < 30:
        needed = 60

    # Real market-session timestamps (UTC-naive, already Mon-Fri & IST-correct)
    times = market_session_timestamps(symbol, interval, days, needed)
    if not times:
        times = [datetime.utcnow() - timedelta(minutes=i * step) for i in range(needed)][::-1]

    vol = base_price * 0.0012 * (step ** 0.5)
    candles = []
    price = base_price
    for i, ts in enumerate(times):
        drift = math.sin(i / 9.0) * vol * 2 + math.sin(i / 3.3) * vol
        o = price
        c = o + drift
        if abs(c - o) < vol * 0.15:
            c = o + (vol * 0.4 if i % 2 == 0 else -vol * 0.4)
        hi = max(o, c) + abs(math.cos(i / 2.0)) * vol * 0.8
        lo = min(o, c) - abs(math.sin(i / 2.5)) * vol * 0.8
        v = int(1_000_000 + abs(math.sin(i / 4.0)) * 8_000_000)
        candles.append([int(ts.timestamp()), round(o, 2), round(hi, 2), round(lo, 2), round(c, 2), v])
        price = c

    count = store_market_data(symbol, interval, candles, replace=True)

    return jsonify({
        'message': f'Loaded {count} simulated candles (live feed unavailable)',
        'symbol': symbol,
        'interval': interval,
        'count': count,
        'source': 'simulated'
    }), 200


# ============== Raj Sniper — 10-in-1 Indicator Engine ==============

def _ema(values, period):
    """Exponential moving average series (same length, None until warmed up)."""
    if not values:
        return []
    k = 2 / (period + 1)
    out = [None] * len(values)
    sma = sum(values[:period]) / period if len(values) >= period else values[0]
    out[min(period - 1, len(values) - 1)] = sma
    prev = sma
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def _sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _rsi(closes, period=14):
    if len(closes) < period + 1:
        return None
    gains, losses = 0.0, 0.0
    for i in range(-period, 0):
        ch = closes[i] - closes[i - 1]
        if ch >= 0:
            gains += ch
        else:
            losses -= ch
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def _stochastic(highs, lows, closes, period=14):
    if len(closes) < period:
        return None
    hh = max(highs[-period:])
    ll = min(lows[-period:])
    if hh == ll:
        return 50.0
    return (closes[-1] - ll) / (hh - ll) * 100


def _bollinger(closes, period=20, mult=2):
    if len(closes) < period:
        return None
    window = closes[-period:]
    mean = sum(window) / period
    var = sum((x - mean) ** 2 for x in window) / period
    sd = var ** 0.5
    return mean - mult * sd, mean, mean + mult * sd


def _atr(highs, lows, closes, period=14):
    if len(closes) < period + 1:
        return None
    trs = []
    for i in range(-period, 0):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        trs.append(tr)
    return sum(trs) / period


def compute_sniper(candles):
    """candles: list of dicts (oldest->newest) with open/high/low/close/volume.
    Returns aggregated signal from 10 indicators + per-indicator breakdown."""
    closes = [c['close'] for c in candles]
    highs = [c['high'] for c in candles]
    lows = [c['low'] for c in candles]
    vols = [c['volume'] for c in candles]
    n = len(closes)
    signals = []  # each: {name, signal, detail}

    def add(name, sig, detail):
        signals.append({'name': name, 'signal': sig, 'detail': detail})

    price = closes[-1] if closes else 0

    # 1. RSI(14)
    rsi = _rsi(closes)
    if rsi is not None:
        add('RSI (14)', 'BUY' if rsi < 35 else 'SELL' if rsi > 65 else 'HOLD', f'{rsi:.1f}')

    # 2. MACD(12,26,9)
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    if ema12[-1] is not None and ema26[-1] is not None:
        macd_line = [ (a - b) if (a is not None and b is not None) else None
                      for a, b in zip(ema12, ema26) ]
        valid = [m for m in macd_line if m is not None]
        signal_line = _ema(valid, 9)
        macd_v = valid[-1]
        sig_v = signal_line[-1] if signal_line and signal_line[-1] is not None else 0
        add('MACD', 'BUY' if macd_v > sig_v else 'SELL' if macd_v < sig_v else 'HOLD',
            f'{macd_v:.1f}/{sig_v:.1f}')

    # 3. EMA 9/21 crossover
    e9, e21 = _ema(closes, 9), _ema(closes, 21)
    if e9[-1] and e21[-1]:
        add('EMA 9/21', 'BUY' if e9[-1] > e21[-1] else 'SELL', f'{e9[-1]:.0f}/{e21[-1]:.0f}')

    # 4. SMA(50) trend
    sma50 = _sma(closes, 50)
    if sma50:
        add('SMA 50 Trend', 'BUY' if price > sma50 else 'SELL', f'{sma50:.0f}')

    # 5. Bollinger Bands
    bb = _bollinger(closes)
    if bb:
        lo, mid, hi = bb
        add('Bollinger', 'BUY' if price <= lo else 'SELL' if price >= hi else 'HOLD',
            f'{lo:.0f}-{hi:.0f}')

    # 6. Stochastic
    st = _stochastic(highs, lows, closes)
    if st is not None:
        add('Stochastic', 'BUY' if st < 20 else 'SELL' if st > 80 else 'HOLD', f'{st:.0f}')

    # 7. Momentum / ROC(10)
    if n > 10:
        roc = (closes[-1] - closes[-11]) / closes[-11] * 100
        add('Momentum (ROC)', 'BUY' if roc > 0.2 else 'SELL' if roc < -0.2 else 'HOLD', f'{roc:+.2f}%')

    # 8. ATR-based volatility breakout
    atr = _atr(highs, lows, closes)
    if atr is not None and n > 2:
        move = closes[-1] - closes[-2]
        add('ATR Breakout', 'BUY' if move > atr * 0.5 else 'SELL' if move < -atr * 0.5 else 'HOLD',
            f'ATR {atr:.0f}')

    # 9. Volume trend
    if n > 20:
        recent_v = sum(vols[-5:]) / 5
        avg_v = sum(vols[-20:]) / 20
        up = closes[-1] >= closes[-2]
        if recent_v > avg_v * 1.1:
            add('Volume', 'BUY' if up else 'SELL', f'{recent_v/avg_v:.1f}x')
        else:
            add('Volume', 'HOLD', f'{recent_v/avg_v:.1f}x')

    # 10. Price action (higher highs / lower lows over last 5)
    if n > 5:
        hh = highs[-1] > max(highs[-6:-1])
        ll = lows[-1] < min(lows[-6:-1])
        add('Price Action', 'BUY' if hh else 'SELL' if ll else 'HOLD',
            'HH' if hh else 'LL' if ll else 'range')

    buys = sum(1 for s in signals if s['signal'] == 'BUY')
    sells = sum(1 for s in signals if s['signal'] == 'SELL')
    holds = sum(1 for s in signals if s['signal'] == 'HOLD')
    total = max(len(signals), 1)

    if buys > sells and buys >= max(holds, 1):
        final = 'BUY'
        confidence = round(buys / total * 100)
    elif sells > buys and sells >= max(holds, 1):
        final = 'SELL'
        confidence = round(sells / total * 100)
    else:
        final = 'HOLD'
        confidence = round(holds / total * 100)

    return {
        'signal': final,
        'confidence': confidence,
        'buys': buys, 'sells': sells, 'holds': holds,
        'indicators': signals,
    }


def backtest_sniper(candles, lookback=120):
    """Walk forward: at each bar compute the signal and check the next bar's
    direction. Returns win/loss rate of directional (BUY/SELL) calls."""
    wins, losses, trades = 0, 0, 0
    start = max(55, len(candles) - lookback)
    for i in range(start, len(candles) - 1):
        window = candles[:i + 1]
        res = compute_sniper(window)
        sig = res['signal']
        if sig == 'HOLD':
            continue
        nxt = candles[i + 1]['close'] - candles[i]['close']
        trades += 1
        if (sig == 'BUY' and nxt > 0) or (sig == 'SELL' and nxt < 0):
            wins += 1
        else:
            losses += 1
    win_rate = round(wins / trades * 100, 1) if trades else 0
    loss_rate = round(losses / trades * 100, 1) if trades else 0
    return {'trades': trades, 'wins': wins, 'losses': losses,
            'winRate': win_rate, 'lossRate': loss_rate}


@app.route('/api/market-data/sniper', methods=['GET'])
def raj_sniper():
    """Raj Sniper — 10 indicators fused into one BUY/SELL/HOLD signal,
    plus a walk-forward win/loss rate."""
    symbol = request.args.get('symbol')
    interval = request.args.get('interval', '5m')
    if not symbol:
        return jsonify({'message': 'Symbol required'}), 400

    data = MarketData.query.filter_by(symbol=symbol.upper(), interval=interval).order_by(
        MarketData.timestamp.asc()
    ).limit(2000).all()

    candles = []
    for item in data:
        d = item.to_dict()
        if d['open'] and round((d['close'] - d['open']) / d['open'] * 100, 2) == 0.0:
            continue
        candles.append(d)

    if len(candles) < 30:
        return jsonify({'message': 'Not enough data for analysis. Refresh first.',
                        'signal': 'HOLD', 'confidence': 0, 'indicators': []}), 200

    result = compute_sniper(candles)
    result['backtest'] = backtest_sniper(candles)
    result['symbol'] = symbol.upper()
    result['interval'] = interval
    result['lastPrice'] = candles[-1]['close']
    return jsonify(result), 200


# ============== Options Chain + Super Orders (LIVE) ==============

# Underlying for the option chain: securityId + chain segment + the F&O
# segment the options actually trade on + a fallback lot size.
OPTION_UNDERLYINGS = {
    'NIFTY 50':  {'scrip': 13, 'chainSeg': 'IDX_I', 'fnoSeg': 'NSE_FNO', 'name': 'NIFTY',    'lot': 75},
    'BANKNIFTY': {'scrip': 25, 'chainSeg': 'IDX_I', 'fnoSeg': 'NSE_FNO', 'name': 'BANKNIFTY','lot': 35},
    'FINNIFTY':  {'scrip': 27, 'chainSeg': 'IDX_I', 'fnoSeg': 'NSE_FNO', 'name': 'FINNIFTY', 'lot': 65},
    'SENSEX':    {'scrip': 51, 'chainSeg': 'IDX_I', 'fnoSeg': 'BSE_FNO', 'name': 'SENSEX',   'lot': 20},
}

# In-memory cache of resolved option securityIds, keyed by underlying name.
_SCRIP_CACHE = {}
SCRIP_MASTER_URL = 'https://images.dhan.co/api-data/api-scrip-master.csv'


def resolve_option_scrips(underlying_name):
    """Fetch & cache Dhan scrip master rows for one underlying's options.
    Returns dict keyed (expiry 'YYYY-MM-DD', strike float, 'CE'/'PE') ->
    {securityId, lotSize, tradingSymbol}. Best-effort; empty on failure."""
    if underlying_name in _SCRIP_CACHE:
        return _SCRIP_CACHE[underlying_name]

    import csv, io
    result = {}
    try:
        r = requests.get(SCRIP_MASTER_URL, timeout=25)
        if r.status_code != 200:
            _SCRIP_CACHE[underlying_name] = result
            return result

        reader = csv.DictReader(io.StringIO(r.text))
        for row in reader:
            # Column names vary slightly; match defensively.
            inst = (row.get('SEM_INSTRUMENT_NAME') or row.get('SEM_EXCH_INSTRUMENT_TYPE') or '').upper()
            if 'OPT' not in inst:
                continue
            sym = (row.get('SEM_TRADING_SYMBOL') or row.get('SEM_CUSTOM_SYMBOL') or '').upper()
            under = (row.get('SM_SYMBOL_NAME') or row.get('SEM_CUSTOM_SYMBOL') or sym).upper()
            if underlying_name not in under and underlying_name not in sym:
                continue
            opt = (row.get('SEM_OPTION_TYPE') or '').upper()
            if opt not in ('CE', 'PE'):
                continue
            try:
                strike = float(row.get('SEM_STRIKE_PRICE') or 0)
            except ValueError:
                continue
            expiry = (row.get('SEM_EXPIRY_DATE') or '')[:10]
            sec_id = row.get('SEM_SMST_SECURITY_ID') or row.get('SEM_SECURITY_ID')
            try:
                lot = int(float(row.get('SEM_LOT_UNITS') or 0))
            except ValueError:
                lot = 0
            if sec_id:
                result[(expiry, strike, opt)] = {
                    'securityId': str(sec_id), 'lotSize': lot, 'tradingSymbol': sym
                }
    except Exception as e:
        print(f"Scrip master fetch failed: {e}")

    _SCRIP_CACHE[underlying_name] = result
    return result


@app.route('/api/options/expiry', methods=['GET'])
@token_required
def option_expiry(current_user):
    """Expiry list for an index underlying."""
    symbol = request.args.get('symbol', '').upper()
    u = OPTION_UNDERLYINGS.get(symbol)
    if not u:
        return jsonify({'message': f'Options not supported for {symbol}'}), 400

    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401

    try:
        r = requests.post(f"{DHAN_API_BASE}/optionchain/expirylist",
                          headers=dhan_headers(token, client_id),
                          json={'UnderlyingScrip': u['scrip'], 'UnderlyingSeg': u['chainSeg']},
                          timeout=12)
        if r.status_code != 200:
            return jsonify({'message': f'Dhan {r.status_code}', 'detail': r.text[:200]}), r.status_code
        data = r.json()
        return jsonify({'symbol': symbol, 'expiries': data.get('data', [])}), 200
    except Exception as e:
        return jsonify({'message': str(e)}), 500


@app.route('/api/options/chain', methods=['GET'])
@token_required
def option_chain(current_user):
    """Option chain trimmed to 5 ITM + ATM + 1 OTM for each of CE & PE."""
    symbol = request.args.get('symbol', '').upper()
    expiry = request.args.get('expiry')
    u = OPTION_UNDERLYINGS.get(symbol)
    if not u:
        return jsonify({'message': f'Options not supported for {symbol}'}), 400
    if not expiry:
        return jsonify({'message': 'expiry required'}), 400

    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401

    try:
        r = requests.post(f"{DHAN_API_BASE}/optionchain",
                          headers=dhan_headers(token, client_id),
                          json={'UnderlyingScrip': u['scrip'], 'UnderlyingSeg': u['chainSeg'], 'Expiry': expiry},
                          timeout=15)
        if r.status_code != 200:
            return jsonify({'message': f'Dhan {r.status_code}', 'detail': r.text[:200]}), r.status_code

        payload = r.json().get('data', {})
        spot = payload.get('last_price', 0)
        oc = payload.get('oc', {})  # { "strike": {"ce": {...}, "pe": {...}} }
        if not oc:
            return jsonify({'message': 'Empty option chain', 'spot': spot, 'rows': []}), 200

        strikes = sorted(float(s) for s in oc.keys())
        # nearest strike to spot = ATM
        atm = min(strikes, key=lambda s: abs(s - spot))
        atm_idx = strikes.index(atm)
        step = (strikes[1] - strikes[0]) if len(strikes) > 1 else 50

        # Window: 5 below ATM .. 5 above ATM
        lo = max(0, atm_idx - 5)
        hi = min(len(strikes), atm_idx + 6)
        window = strikes[lo:hi]

        scrips = resolve_option_scrips(u['name'])

        def leg(strike, kind):
            node = oc.get(f"{strike:.6f}", {}) or oc.get(str(strike), {})
            side = node.get(kind.lower(), {}) or {}
            info = scrips.get((expiry, strike, kind), {})
            return {
                'ltp': side.get('last_price', 0),
                'oi': side.get('oi', 0),
                'volume': side.get('volume', 0),
                'iv': side.get('implied_volatility', 0),
                'securityId': info.get('securityId'),
                'lotSize': info.get('lotSize') or u['lot'],
            }

        rows = []
        for s in window:
            ce_itm = s < atm            # CE in-the-money when strike below spot
            pe_itm = s > atm
            # CE: keep 5 ITM + ATM + 1 OTM  -> strike <= atm + 1 step
            ce_ok = s <= atm + step + 1e-6
            # PE: keep 5 ITM + ATM + 1 OTM  -> strike >= atm - 1 step
            pe_ok = s >= atm - step - 1e-6
            rows.append({
                'strike': s,
                'isATM': abs(s - atm) < 1e-6,
                'ce': {**leg(s, 'CE'), 'moneyness': 'ITM' if ce_itm else ('ATM' if s == atm else 'OTM')} if ce_ok else None,
                'pe': {**leg(s, 'PE'), 'moneyness': 'ITM' if pe_itm else ('ATM' if s == atm else 'OTM')} if pe_ok else None,
            })

        return jsonify({
            'symbol': symbol, 'expiry': expiry, 'spot': spot, 'atm': atm,
            'fnoSeg': u['fnoSeg'], 'lotSize': u['lot'],
            'scripResolved': bool(scrips),
            'rows': rows,
        }), 200
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({'message': str(e)}), 500


@app.route('/api/orders/super', methods=['POST'])
@token_required
def place_super_order(current_user):
    """Place a Dhan Super Order (entry + target + stoploss + trailing)."""
    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401

    body = request.get_json() or {}
    required = ['securityId', 'exchangeSegment', 'transactionType', 'quantity', 'price']
    missing = [k for k in required if not body.get(k)]
    if missing:
        return jsonify({'message': f'Missing: {", ".join(missing)}'}), 400

    txn = body['transactionType'].upper()
    price = float(body['price'])
    target = float(body.get('targetPrice', 0) or 0)
    sl = float(body.get('stopLossPrice', 0) or 0)
    trail = float(body.get('trailingJump', 0) or 0)

    # Mirror Dhan's leg validation so the user gets a clear error pre-flight
    if target <= 0 and sl <= 0:
        return jsonify({'message': 'Provide at least a Target or Stop-Loss'}), 400
    if txn == 'BUY':
        if target and target <= price:
            return jsonify({'message': 'For BUY, Target must be greater than entry price'}), 400
        if sl and sl >= price:
            return jsonify({'message': 'For BUY, Stop-Loss must be less than entry price'}), 400
    elif txn == 'SELL':
        if target and target >= price:
            return jsonify({'message': 'For SELL, Target must be less than entry price'}), 400
        if sl and sl <= price:
            return jsonify({'message': 'For SELL, Stop-Loss must be greater than entry price'}), 400

    payload = {
        'dhanClientId': client_id,
        'transactionType': txn,
        'exchangeSegment': body['exchangeSegment'].upper(),
        'productType': body.get('productType', 'INTRADAY').upper(),
        'orderType': body.get('orderType', 'LIMIT').upper(),
        'securityId': str(body['securityId']),
        'quantity': int(body['quantity']),
        'price': price,
        'targetPrice': target,
        'stopLossPrice': sl,
        'trailingJump': trail,
    }

    try:
        r = requests.post(f"{DHAN_API_BASE}/super/orders",
                          headers=dhan_headers(token, client_id),
                          json=payload, timeout=12)
        print(f"Super order -> {r.status_code}: {r.text[:200]}")
        data = r.json() if r.text else {}
        if r.status_code in (200, 201):
            return jsonify({'status': 'success', 'message': 'Super order placed',
                            'orderId': data.get('orderId'), 'orderStatus': data.get('orderStatus'),
                            'response': data}), 200
        return jsonify({'status': 'error', 'message': data.get('errorMessage') or f'Dhan {r.status_code}',
                        'detail': r.text[:300]}), r.status_code
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/orders/list', methods=['GET'])
@token_required
def list_super_orders(current_user):
    """Live super order book from Dhan (GET /super/orders)."""
    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401
    try:
        r = requests.get(f"{DHAN_API_BASE}/super/orders",
                         headers=dhan_headers(token, client_id), timeout=12)
        if r.status_code != 200:
            return jsonify({'message': f'Dhan {r.status_code}', 'detail': r.text[:200]}), r.status_code
        data = r.json()
        orders = data.get('data', data) if isinstance(data, dict) else data
        return jsonify({'orders': orders or []}), 200
    except Exception as e:
        return jsonify({'message': str(e)}), 500


@app.route('/api/orders/super/<order_id>', methods=['DELETE'])
@token_required
def cancel_super_order(current_user, order_id):
    """Exit/cancel a super order. Cancelling ENTRY_LEG cancels all legs."""
    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401
    leg = request.args.get('leg', 'ENTRY_LEG')
    try:
        r = requests.delete(f"{DHAN_API_BASE}/super/orders/{order_id}/{leg}",
                            headers=dhan_headers(token, client_id), timeout=12)
        data = r.json() if r.text else {}
        if r.status_code in (200, 202):
            return jsonify({'status': 'success', 'message': 'Order cancelled / exited', 'response': data}), 200
        return jsonify({'status': 'error', 'message': data.get('errorMessage') or f'Dhan {r.status_code}',
                        'detail': r.text[:300]}), r.status_code
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/orders/super/<order_id>', methods=['PUT'])
@token_required
def modify_super_order(current_user, order_id):
    """Modify a super order leg (update entry price / target / stop-loss / trailing)."""
    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'message': 'Dhan token not configured', 'code': 'NO_CREDENTIALS'}), 401

    body = request.get_json() or {}
    leg = (body.get('legName') or 'ENTRY_LEG').upper()

    if leg == 'TARGET_LEG':
        payload = {'orderId': str(order_id), 'legName': 'TARGET_LEG',
                   'targetPrice': float(body.get('targetPrice', 0) or 0)}
    elif leg == 'STOP_LOSS_LEG':
        payload = {'orderId': str(order_id), 'legName': 'STOP_LOSS_LEG',
                   'stopLossPrice': float(body.get('stopLossPrice', 0) or 0),
                   'trailingJump': float(body.get('trailingJump', 0) or 0)}
    else:
        payload = {'orderId': str(order_id), 'orderType': body.get('orderType', 'LIMIT').upper(),
                   'legName': 'ENTRY_LEG', 'quantity': int(body.get('quantity', 0) or 0),
                   'price': float(body.get('price', 0) or 0),
                   'targetPrice': float(body.get('targetPrice', 0) or 0),
                   'stopLossPrice': float(body.get('stopLossPrice', 0) or 0),
                   'trailingJump': float(body.get('trailingJump', 0) or 0)}

    try:
        r = requests.put(f"{DHAN_API_BASE}/super/orders/{order_id}",
                         headers=dhan_headers(token, client_id), json=payload, timeout=12)
        data = r.json() if r.text else {}
        if r.status_code in (200, 202):
            return jsonify({'status': 'success', 'message': 'Order modified', 'response': data}), 200
        return jsonify({'status': 'error', 'message': data.get('errorMessage') or f'Dhan {r.status_code}',
                        'detail': r.text[:300]}), r.status_code
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/account/details', methods=['GET'])
@token_required
def get_account_details(current_user):
    """Get live account details from Dhan API (funds, holdings, positions)."""
    dhan_token, dhan_client_id = get_dhan_credentials()

    if not dhan_token:
        return jsonify({
            'status': 'error',
            'message': 'Dhan token not configured. Click "Set Dhan Token" and enter your access token.',
            'code': 'NO_CREDENTIALS'
        }), 401

    headers = dhan_headers(dhan_token, dhan_client_id)

    def dhan_get(path):
        """GET a Dhan endpoint, returning (json, status, error_text)."""
        try:
            r = requests.get(f"{DHAN_API_BASE}{path}", headers=headers, timeout=10)
            print(f"Dhan GET {path} -> {r.status_code}: {r.text[:200]}")
            if r.status_code == 200:
                return r.json(), 200, None
            return None, r.status_code, r.text[:300]
        except Exception as e:
            print(f"Dhan GET {path} exception: {e}")
            return None, 0, str(e)

    # Funds
    funds_json, funds_status, funds_err = dhan_get('/fundlimit')
    if funds_status == 401:
        return jsonify({
            'status': 'error',
            'message': 'Dhan rejected the token (401). Token may be expired or client-id missing.',
            'code': 'UNAUTHORIZED',
            'detail': funds_err
        }), 401

    funds = (funds_json or {}).get('data', funds_json or {}) or {}

    # Holdings
    holdings_json, _, _ = dhan_get('/holdings')
    holdings = (holdings_json or {}).get('data', []) if isinstance(holdings_json, dict) else (holdings_json or [])

    # Positions
    positions_json, _, _ = dhan_get('/positions')
    positions = (positions_json or {}).get('data', []) if isinstance(positions_json, dict) else (positions_json or [])

    available = funds.get('availabelBalance', funds.get('availableBalance', 0)) or 0
    sod_limit = funds.get('sodLimit', 0) or 0
    utilized = funds.get('utilizedAmount', 0) or 0
    withdrawable = funds.get('withdrawableBalance', 0) or 0
    collateral = funds.get('collateralAmount', 0) or 0

    return jsonify({
        'status': 'success' if funds_json is not None else 'partial',
        'availableBalance': available,
        'sodLimit': sod_limit,
        'utilizedAmount': utilized,
        'withdrawableBalance': withdrawable,
        'collateralAmount': collateral,
        'holdings': holdings,
        'positions': positions,
        'source': 'Dhan Live API',
        'fundsError': funds_err
    }), 200


@app.route('/api/account/kill-switch', methods=['POST'])
@token_required
def kill_switch(current_user):
    """Activate Dhan Kill Switch (blocks all new trading for the day)."""
    dhan_token, dhan_client_id = get_dhan_credentials()

    if not dhan_token:
        return jsonify({
            'status': 'error',
            'message': 'Dhan token not configured.',
            'code': 'NO_CREDENTIALS'
        }), 401

    headers = dhan_headers(dhan_token, dhan_client_id)

    try:
        # Dhan kill switch: POST /killswitch?killSwitchStatus=ACTIVATE
        url = f"{DHAN_API_BASE}/killswitch?killSwitchStatus=ACTIVATE"
        response = requests.post(url, headers=headers, json={}, timeout=10)
        print(f"Kill Switch POST -> {response.status_code}: {response.text[:200]}")

        if response.status_code == 200:
            return jsonify({
                'status': 'success',
                'message': 'Kill Switch ACTIVATED — all new trading is blocked for today.',
                'response': response.json(),
                'timestamp': datetime.utcnow().isoformat()
            }), 200
        return jsonify({
            'status': 'error',
            'message': f'Dhan returned status {response.status_code}',
            'detail': response.text[:300],
            'timestamp': datetime.utcnow().isoformat()
        }), response.status_code

    except Exception as e:
        print(f"Kill switch error: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Error activating kill switch: {str(e)}',
            'code': 'API_ERROR',
            'timestamp': datetime.utcnow().isoformat()
        }), 500


@app.route('/api/account/kill-switch-status', methods=['GET'])
@token_required
def kill_switch_status(current_user):
    """Check Dhan Kill Switch status."""
    dhan_token, dhan_client_id = get_dhan_credentials()

    if not dhan_token:
        return jsonify({
            'status': 'error',
            'message': 'Dhan token not configured.',
            'code': 'NO_CREDENTIALS'
        }), 401

    headers = dhan_headers(dhan_token, dhan_client_id)

    try:
        url = f"{DHAN_API_BASE}/killswitch"
        response = requests.get(url, headers=headers, timeout=10)
        print(f"Kill Switch status GET -> {response.status_code}: {response.text[:200]}")

        if response.status_code == 200:
            data = response.json()
            inner = data.get('data', data) if isinstance(data, dict) else {}
            return jsonify({
                'status': 'success',
                'killSwitchStatus': inner.get('killSwitchStatus', data.get('killSwitchStatus', 'UNKNOWN')),
                'dhanClientId': inner.get('dhanClientId', data.get('dhanClientId')),
                'timestamp': datetime.utcnow().isoformat()
            }), 200
        return jsonify({
            'status': 'error',
            'message': f'Dhan returned status {response.status_code}',
            'detail': response.text[:300],
            'timestamp': datetime.utcnow().isoformat()
        }), response.status_code

    except Exception as e:
        print(f"Kill switch status error: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Error checking kill switch status: {str(e)}',
            'code': 'API_ERROR',
            'timestamp': datetime.utcnow().isoformat()
        }), 500


# User Routes
@app.route('/api/users/profile', methods=['GET'])
@token_required
def get_profile(current_user):
    """Get user profile"""
    return jsonify(current_user.to_dict()), 200


@app.route('/api/users/balance', methods=['GET'])
@token_required
def get_balance(current_user):
    """Get user balance"""
    return jsonify({
        'username': current_user.username,
        'balance': current_user.balance
    }), 200


# Dhan API Test Route
@app.route('/api/dhan/test', methods=['GET'])
def dhan_test():
    """Test Dhan API connection using /fundlimit."""
    token, client_id = get_dhan_credentials()
    if not token:
        return jsonify({'dhan_api_status': 'no_token'}), 401
    try:
        response = requests.get(
            f"{DHAN_API_BASE}/fundlimit",
            headers=dhan_headers(token, client_id),
            timeout=10
        )
        return jsonify({
            'dhan_api_status': 'connected' if response.status_code == 200 else 'failed',
            'status_code': response.status_code,
            'response': response.text[:300]
        }), response.status_code
    except Exception as e:
        return jsonify({'dhan_api_status': 'error', 'error': str(e)}), 500


# ============== Database Setup ==============

@app.before_request
def init_db():
    """Initialize database tables and demo user on first request"""
    if not hasattr(app, '_db_initialized'):
        try:
            with app.app_context():
                db.create_all()

                # Create demo user if it doesn't exist
                demo_user = User.query.filter_by(username='demo').first()
                if not demo_user:
                    demo_user = User(
                        username='demo',
                        email='demo@algotrade.com',
                        balance=100000.0
                    )
                    demo_user.set_password('demo123')
                    db.session.add(demo_user)
                    db.session.commit()
                    print("✅ Demo user created (username: demo, password: demo123)")

            app._db_initialized = True
            print("✅ Database tables created/verified")
        except Exception as e:
            print(f"⚠️  Database initialization warning: {e}")


# ============== Error Handlers ==============

@app.errorhandler(404)
def not_found(error):
    return jsonify({'message': 'Endpoint not found'}), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return jsonify({'message': 'Internal server error'}), 500


# ============== Main ==============

if __name__ == '__main__':
    with app.app_context():
        try:
            db.create_all()
            print("✅ Database tables created!")
        except Exception as e:
            print(f"⚠️  Database initialization warning: {e}")

    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True
    )
