# 🚀 Algo Trade - Trading Platform

A modern, web-based algorithmic trading platform built with Flask and integrated with Dhan API.

## 📋 Project Structure

```
Algo Trade/
├── app.py                 # Flask application (Main Backend)
├── test_dhan.py          # Dhan API test script
├── index.html            # Frontend dashboard
├── requirements.txt      # Python dependencies
├── .env                  # Environment variables
├── algo_database.sql     # Database schema
├── setup.sh              # Setup script
└── README.md             # This file
```

## 🔐 API Credentials

```
API Key: e97230e9
API Secret: 7f36c9de-e677-49d6-a7e5-9ab8304ecc58
Status: Active ✅
```

## 📊 Database Structure

### Users Table
- id (Primary Key)
- username (Unique)
- email (Unique)
- password_hash
- api_key
- balance (Default: 0.00)
- status (active, inactive, suspended)
- created_at, updated_at, last_login

### Market Data Table
- id (Primary Key)
- symbol (Stock symbol)
- price (Current price)
- open_price, high_price, low_price
- volume
- change_percent
- timestamp
- exchange

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.8+
- MySQL/MariaDB
- pip package manager

### 2. Installation

```bash
# Clone/Download the project to:
# /Users/apple/Documents/GitHub/Algo Trade/App v1.1

# Navigate to project directory
cd "/Users/apple/Documents/GitHub/Algo Trade/App v1.1"

# Make setup script executable
chmod +x setup.sh

# Run setup
./setup.sh
```

### 3. Manual Setup (if needed)

```bash
# Install dependencies
pip install -r requirements.txt

# Create database
mysql -u root -p < algo_database.sql

# Update .env with your MySQL password
nano .env
```

### 4. Run the Application

```bash
# Start Flask server
python3 app.py
```

The application will be available at: **http://localhost:5000**

## 👥 Demo Users

| Username | Password | Balance |
|----------|----------|---------|
| trader1 | password123 | ₹100,000 |
| trader2 | password123 | ₹50,000 |
| trader3 | password123 | ₹75,000 |
| trader4 | password123 | ₹120,000 |

## 🔌 API Endpoints

### Authentication
```
POST /api/auth/register
POST /api/auth/login
```

### Market Data
```
GET /api/market-data              # Get all market data
GET /api/market-data/<symbol>     # Get data for specific symbol
POST /api/market-data/update      # Update from Dhan API (requires auth)
```

### User Profile
```
GET /api/users/profile            # Get user profile (requires auth)
GET /api/users/balance            # Get user balance (requires auth)
```

### Dhan API
```
GET /api/dhan/test                # Test Dhan API connection
```

## 🧪 Testing Dhan API

```bash
# Run the test script
python3 test_dhan.py
```

Expected output:
```
============================================================
🔍 DHAN API CONNECTION TEST
============================================================

✅ TEST 1: Checking Credentials
API Key: e97230e9
API Secret: 7f36c9de-e6***
Base URL: https://api.dhan.co

✅ TEST 2: Making API Request
Request URL: https://api.dhan.co/v1/account
Status Code: 200
✅ API Connection SUCCESS!
```

## 🌐 Frontend Features

- **Login/Authentication**: Secure user login
- **Dashboard Overview**: Real-time market data
- **Market Data**: View stock prices and changes
- **Portfolio**: Track your holdings
- **Trading**: Place buy/sell orders
- **Order History**: View all orders
- **User Profile**: Manage account settings

## 🔑 Key Features

1. **Real-time Market Data**: Fetches from Dhan API
2. **User Authentication**: JWT-based token system
3. **Portfolio Management**: Track holdings and P&L
4. **Order Management**: BUY/SELL orders
5. **Responsive Design**: Works on desktop and mobile
6. **Secure**: Password hashing with Werkzeug

## 📝 Configuration Files

### .env
```
DHAN_API_KEY=e97230e9
DHAN_API_SECRET=7f36c9de-e677-49d6-a7e5-9ab8304ecc58
DB_NAME=algo
DB_USER=root
DB_PASSWORD=your_password
```

### requirements.txt
```
Flask==2.3.0
Flask-CORS==4.0.0
Flask-SQLAlchemy==3.0.0
PyMySQL==1.1.0
python-dotenv==1.0.0
requests==2.31.0
PyJWT==2.8.0
Werkzeug==2.3.0
gunicorn==21.2.0
```

## 🚢 Deployment

### To Server (143.198.183.52)

```bash
# Create directory on server
ssh -i ~/Downloads/Dhan\ Project/dhanautomate root@143.198.183.52 "mkdir -p /opt/trading-bot"

# Copy files
scp -i ~/Downloads/Dhan\ Project/dhanautomate -r ./* root@143.198.183.52:/opt/trading-bot/

# SSH into server
ssh -i ~/Downloads/Dhan\ Project/dhanautomate root@143.198.183.52

# Install on server
cd /opt/trading-bot
pip install -r requirements.txt
python3 app.py
```

### Update paths in code:
```python
# Change from:
DB_HOST=localhost

# To:
DB_HOST=143.198.183.52

# Or database on local machine with proper network settings
```

## 🔍 Troubleshooting

### MySQL Connection Error
```bash
# Make sure MySQL is running
mysql -u root -p

# If error, check credentials in .env
```

### Dhan API Error
```bash
# Test API connection
python3 test_dhan.py

# Check credentials
cat .env | grep DHAN
```

### Port Already in Use
```bash
# If port 5000 is busy, change in app.py:
app.run(host='0.0.0.0', port=5001, debug=True)
```

## 📚 Resources

- [Dhan API Documentation](https://digilucks.com)
- [Flask Documentation](https://flask.palletsprojects.com/)
- [MySQL Documentation](https://dev.mysql.com/doc/)

## 📞 Support

For issues or questions, check:
1. API credentials are correct
2. MySQL is running
3. Port 5000 is available
4. Python 3.8+ is installed

## 📄 License

Confidential - Algo Trade Project

---

**Version**: 1.0.0  
**Last Updated**: 2024  
**Status**: Development ✅
# algo
