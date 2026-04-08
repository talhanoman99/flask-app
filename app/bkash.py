import time
import requests
from flask import current_app

# Module-level token cache: { 'id_token': str, 'expires_at': float }
_token_cache: dict = {}


def _headers_grant():
    """Headers for token/grant: username + password as plain headers."""
    return {
        'username':     current_app.config['BKASH_USERNAME'],
        'password':     current_app.config['BKASH_PASSWORD'],
        'Content-Type': 'application/json',
    }


def _headers_bearer(id_token: str):
    """Build Authorization: Bearer header for API calls."""
    return {
        'Authorization': f'Bearer {id_token}',
        'X-APP-Key': current_app.config['BKASH_APP_KEY'],
        'Content-Type': 'application/json',
    }


def grant_token() -> str:
    """Call bKash token/grant and return the id_token."""
    url = f"{current_app.config['BKASH_BASE_URL']}/tokenized/checkout/token/grant"
    payload = {
        'app_key':    current_app.config['BKASH_APP_KEY'],
        'app_secret': current_app.config['BKASH_APP_SECRET'],
    }
    resp = requests.post(url, json=payload, headers=_headers_grant(), timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get('statusCode') != '0000':
        raise RuntimeError(f"bKash token grant failed: {data}")
    return data['id_token']


def get_valid_token() -> str:
    """Return cached id_token if still valid, otherwise refresh."""
    now = time.time()
    if _token_cache.get('id_token') and _token_cache.get('expires_at', 0) > now + 60:
        return _token_cache['id_token']
    id_token = grant_token()
    _token_cache['id_token'] = id_token
    _token_cache['expires_at'] = now + 3600  # 1-hour lifetime
    return id_token


def create_payment(amount: str, invoice_no: str, client_id: str, callback_url: str) -> dict:
    """Create a bKash payment and return the full response dict."""
    id_token = get_valid_token()
    url = f"{current_app.config['BKASH_BASE_URL']}/tokenized/checkout/create"
    payload = {
        'mode':             '0011',
        'payerReference':   client_id,
        'callbackURL':      callback_url,
        'amount':           amount,
        'currency':         'BDT',
        'intent':           'sale',
        'merchantInvoiceNumber': invoice_no,
    }
    resp = requests.post(url, json=payload, headers=_headers_bearer(id_token), timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get('statusCode') != '0000':
        raise RuntimeError(f"bKash create payment failed: {data}")
    return data


def execute_payment(payment_id: str) -> dict:
    """Execute a bKash payment and return the full response dict."""
    id_token = get_valid_token()
    url = f"{current_app.config['BKASH_BASE_URL']}/tokenized/checkout/execute"
    payload = {'paymentID': payment_id}
    resp = requests.post(url, json=payload, headers=_headers_bearer(id_token), timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get('statusCode') != '0000':
        raise RuntimeError(f"bKash execute payment failed: {data}")
    return data
