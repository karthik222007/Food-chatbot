"""
FoodieAI – Application Entry Point

Usage:
    python run.py                       # development mode
    FLASK_ENV=production python run.py  # production mode
    python run.py --seed                # seed database then run
"""

import os
import sys

from app import create_app

# Determine environment
env = os.environ.get("FLASK_ENV", "development")
app = create_app(env)

if __name__ == "__main__":
    # Optional: seed the database before starting
    if "--seed" in sys.argv:
        from seed_data import seed
        seed()

    port = int(os.environ.get("PORT", 5000))
    debug = env == "development"

    print(f"""
╔══════════════════════════════════════════════╗
║         🍽️  FoodieAI Backend Server           ║
╠══════════════════════════════════════════════╣
║  Environment : {env:<28} ║
║  Port        : {port:<28} ║
║  Debug       : {str(debug):<28} ║
║  Health      : http://localhost:{port}/health    ║
╚══════════════════════════════════════════════╝
""")

    app.run(host="0.0.0.0", port=port, debug=debug)
