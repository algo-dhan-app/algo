import sys
import os
from flask import Flask, jsonify

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

app = Flask(__name__)

try:
    from app import app as flask_app
    # Copy routes and config from imported app
    app = flask_app
    app.debug = False
except Exception as e:
    print(f"Error loading main app: {e}")
    
    @app.route('/api/health')
    def health():
        return jsonify({'status': 'error', 'message': f'Failed to load app: {str(e)}'})
