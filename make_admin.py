"""Usage: python make_admin.py <username>   — makes that user an admin."""
import sys
from app import app
from models import db, User

if len(sys.argv) != 2:
    sys.exit("Usage: python make_admin.py <username>")
with app.app_context():
    user = User.query.filter_by(username=sys.argv[1]).first()
    if not user:
        sys.exit("No such user.")
    user.is_admin = True
    db.session.commit()
    print(f"{user.username} is now an admin.")
