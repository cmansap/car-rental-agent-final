import time
import logging
from urllib.parse import quote
from pydantic import ValidationError
from config import API_TIMEOUT
logger = logging.getLogger(__name__)
import httpx
from config import API_BASE_URL, CUSTOMER_ID
from models import Quote, CommitResult, Rental, TransactionStatus

class APIError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status

def request(method, path, **kwargs):
    attempts = 3 if method == 'GET' else 1
    for attempt in range(attempts):
        try:
            response = httpx.request(method, API_BASE_URL + path, headers={'X-Customer-ID': CUSTOMER_ID}, timeout=API_TIMEOUT, **kwargs)
            logger.info("backend method=%s status=%s attempt=%s", method, response.status_code, attempt + 1)
            if response.status_code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                time.sleep(0.3 * 2**attempt)
                continue
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            raise APIError(f'Backend returned HTTP {exc.response.status_code}', exc.response.status_code) from exc
        except httpx.RequestError as exc:
            logger.warning("backend transport failure method=%s attempt=%s", method, attempt + 1)
            if attempt + 1 < attempts:
                time.sleep(0.3 * 2**attempt)
                continue
            raise APIError('Backend unavailable; transaction outcome may be unknown for writes') from exc
        except ValueError as exc:
            raise APIError('Invalid backend response') from exc

def get_rental(rental_id):
    return Rental.model_validate(request('GET', '/rentals/' + quote(rental_id, safe=''))).model_dump()

def get_quote(req):
    return Quote.model_validate(request('POST', '/quotes', json=req.model_dump()))

def commit_quote(quote_id):
    return CommitResult.model_validate(request('POST', '/quotes/' + quote_id + '/commit'))

def transaction_status(quote_id):
    return TransactionStatus.model_validate(request('GET', '/quotes/' + quote(quote_id, safe='') + '/status'))
