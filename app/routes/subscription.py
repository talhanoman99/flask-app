from flask import Blueprint, jsonify, request, redirect
from app import db
from app.models import Client, Subscription, SubsCriptionPlan, Payment, PendingBkashPayment
from datetime import datetime, timedelta, timezone
from flask_jwt_extended import jwt_required
import uuid
from app import bkash

api = Blueprint('subscription', __name__)


@api.route('/subscribe', methods=['POST'])
@jwt_required()
def subscribe():
    data = request.get_json()
    client_id = data.get('client_id')
    plan = data.get('plan')

    sub_plan = SubsCriptionPlan.query.get(plan)
    if not sub_plan:
        return jsonify({'error': 'Invalid plan. Must be week, month, or year'}), 400

    client = Client.query.get(client_id)
    if not client:
        return jsonify({'error': 'User not found'}), 404

    # Deactivate all existing active subscriptions for this client
    Subscription.query.filter_by(client_id=client_id, is_active=True).update({'is_active': False})

    # Create new subscription
    end_date = Subscription.calculate_end_date(sub_plan.days)
    subscription = Subscription(
        client_id=client_id,
        plan=sub_plan.plan,
        start_date=datetime.utcnow(),
        end_date=end_date,
        is_active=True
    )
    payment = Payment(
        payment_method=data.get('payment_method', 'bKash'),
        payment_transaction_id=data.get('payment_transaction_id', '0000'),
        paid_amount=sub_plan.cost,
        subscription=subscription
    )

    db.session.add(subscription)
    db.session.add(payment)
    db.session.commit()
    db.session.refresh(subscription)
    return jsonify({
        'message': 'Subscription created successfully',
        'subscription_id': subscription.id,
        'plan': plan,
        'start_date': subscription.start_date.isoformat(),
        'end_date': end_date.isoformat()
    }), 201


@api.route('/subscription/status/<string:client_id>', methods=['GET'])
@jwt_required()
def get_subscription_status(client_id):
    if not Client.query.get(client_id):
        return jsonify({'error': 'User not found'}), 404

    # Query directly so we always get the most recent subscription,
    # not whatever the uselist=False relationship cached.
    sub = (
        Subscription.query
        .filter_by(client_id=client_id)
        .order_by(Subscription.created_at.desc())
        .first()
    )

    if not sub:
        return jsonify({'active': False, 'message': 'No subscription found'}), 200

    now = datetime.utcnow()
    is_active = sub.is_active and sub.end_date > now

    return jsonify({
        'active': is_active,
        'plan': sub.plan,
        'start_date': sub.start_date.isoformat(),
        'end_date': sub.end_date.isoformat(),
        'days_remaining': max(0, (sub.end_date - now).days) if is_active else 0
    }), 200


@api.route('/subscription/cancel/<string:client_id>', methods=['POST'])
@jwt_required()
def cancel_subscription(client_id):
    client = Client.query.get(client_id)
    if not client or not client.subscription:
        return jsonify({'error': 'Subscription not found'}), 404

    client.subscription.is_active = False
    db.session.commit()

    return jsonify({'message': 'Subscription cancelled successfully'}), 200


@api.route('/subscription/plans', methods=['GET'])
@jwt_required()
def get_plans():
    plans = SubsCriptionPlan.query.all()
    return jsonify([
        {'plan': p.plan, 'days': p.days, 'cost': str(p.cost)}
        for p in plans
    ]), 200


@api.route('/bkash/create-payment', methods=['POST'])
@jwt_required()
def bkash_create_payment():
    data = request.get_json()
    client_id = data.get('client_id')
    plan = data.get('plan')

    client = Client.query.get(client_id)
    if not client:
        return jsonify({'error': 'Client not found'}), 404

    sub_plan = SubsCriptionPlan.query.get(plan)
    if not sub_plan:
        return jsonify({'error': 'Invalid plan'}), 400

    try:
        from flask import current_app
        callback_url = current_app.config['BKASH_CALLBACK_URL']
        invoice_no = f"INV-{uuid.uuid4().hex[:12].upper()}"
        result = bkash.create_payment(
            amount=str(sub_plan.cost),
            invoice_no=invoice_no,
            client_id=client_id,
            callback_url=callback_url,
        )

        # Store pending payment mapping
        redirect_scheme = data.get('redirect_scheme')
        pending = PendingBkashPayment(
            payment_id=result['paymentID'],
            client_id=client_id,
            plan=plan,
            redirect_scheme=redirect_scheme,
        )
        db.session.add(pending)
        db.session.commit()

        return jsonify({
            'bkashURL': result['bkashURL'],
            'paymentID': result['paymentID'],
        }), 200

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api.route('/bkash/callback', methods=['GET'])
def bkash_callback():
    from flask import current_app
    frontend_url = current_app.config['FRONTEND_URL']

    payment_id = request.args.get('paymentID')
    status = request.args.get('status')

    if status != 'success':
        pending_check = PendingBkashPayment.query.get(payment_id)
        if pending_check and pending_check.redirect_scheme:
            return redirect(f"{pending_check.redirect_scheme}://subscription?payment=cancelled")
        return redirect(f"{frontend_url}/subscription?payment=cancelled")

    try:
        pending = PendingBkashPayment.query.get(payment_id)
        if not pending:
            return redirect(f"{frontend_url}/subscription?payment=failed")

        # Determine redirect base URL based on stored scheme
        if pending.redirect_scheme:
            redirect_base = f"{pending.redirect_scheme}://subscription"
        else:
            redirect_base = f"{frontend_url}/subscription"

        # Execute payment with bKash
        result = bkash.execute_payment(payment_id)
        if result.get('transactionStatus') != 'Completed':
            return redirect(f"{redirect_base}?payment=failed")

        client = Client.query.get(pending.client_id)
        sub_plan = SubsCriptionPlan.query.get(pending.plan)

        if not client or not sub_plan:
            return redirect(f"{redirect_base}?payment=failed")

        # Carry over remaining days from current active subscription (if any)
        now = datetime.utcnow()
        current_sub = (
            Subscription.query
            .filter_by(client_id=pending.client_id, is_active=True)
            .order_by(Subscription.created_at.desc())
            .first()
        )
        remaining_days = 0
        if current_sub and current_sub.end_date > now:
            remaining_days = (current_sub.end_date - now).days

        # Deactivate all existing active subscriptions for this client
        Subscription.query.filter_by(client_id=pending.client_id, is_active=True).update({'is_active': False})

        # Create new subscription + payment (plan days + any carried-over days)
        end_date = now + timedelta(days=sub_plan.days + remaining_days)
        subscription = Subscription(
            client_id=pending.client_id,
            plan=sub_plan.plan,
            start_date=datetime.utcnow(),
            end_date=end_date,
            is_active=True,
        )
        payment = Payment(
            payment_method='bKash',
            payment_transaction_id=result.get('trxID'),
            paid_amount=sub_plan.cost,
            subscription=subscription,
        )

        db.session.add(subscription)
        db.session.add(payment)
        db.session.delete(pending)
        db.session.commit()

        return redirect(f"{redirect_base}?payment=success")

    except Exception as e:
        db.session.rollback()
        return redirect(f"{frontend_url}/subscription?payment=failed")
