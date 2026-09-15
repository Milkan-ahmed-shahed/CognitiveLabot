# app.py
from flask import Flask
import os
import sys

# Force UTF-8 for console output to avoid emoji crash on Windows
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

try:
    import meeting_scheduler
    HAS_SCHEDULER = True
except Exception as e:
    HAS_SCHEDULER = False
    print(f"Meeting scheduler disabled (missing dependencies): {e}")

from routes import bp, UPLOAD_FOLDER  # Import the routes
app = Flask(__name__)

# Ensure folders exist
STATIC_FOLDER = os.path.join(app.root_path, 'static')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(STATIC_FOLDER, exist_ok=True)

# Register the routes
app.register_blueprint(bp)

if __name__ == '__main__':
    if HAS_SCHEDULER:
        try:
            meeting_scheduler.start_scheduler()
        except Exception as e:
            print(f"Scheduler failed to start: {e}")

    # Listen on all interfaces
    app.run(host='0.0.0.0', port=5000)
