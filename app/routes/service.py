from app import db
from app.models import Subscription
from datetime import datetime

def client_has_valid_subscription(client_id):
    sub = (
        Subscription.query
        .filter_by(client_id=client_id, is_active=True)
        .order_by(Subscription.created_at.desc())
        .first()
    )

    if not sub:
        return False
    now = datetime.utcnow()
    return sub.is_active and sub.end_date > now