import json
import time
import logging

from pathlib import Path
from datetime import date, timedelta
from uuid import uuid4
from threading import RLock

from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import PlainTextResponse

from config import QUOTE_EXPIRY_SECONDS
from models import QuoteRequest, Quote, CommitResult


logger = logging.getLogger(__name__)

app = FastAPI(title="Mock Rental API")

rentals = json.loads(
    Path(__file__).with_name("rentals.json").read_text()
)

quotes = {}
results = {}
lock = RLock()


# Customer ownership validation
def owned(rental_id, customer):

    if rental_id == "FAIL429":
        raise HTTPException(429, "Simulated rate limit")

    if rental_id == "FAIL500":
        raise HTTPException(500, "Simulated backend failure")

    rental = rentals.get(rental_id)

    if not rental or rental["customer_id"] != customer:
        raise HTTPException(
            404, "Rental not found or inaccessible"
        )

    return rental


# Endpoint 1: Get rental details
@app.get("/rentals/{rental_id}")
def get_rental(
    rental_id: str,
    x_customer_id: str = Header()
):

    if rental_id == "FAILJSON":
        return PlainTextResponse("invalid JSON")

    if rental_id == "FAILTIMEOUT":
        time.sleep(6)
        raise HTTPException(503, "Simulated slow backend")

    with lock:
        return dict(owned(rental_id, x_customer_id))


# Endpoint 2: Generate a quote
@app.post("/quotes", response_model=Quote)
def create_quote(
    req: QuoteRequest,
    x_customer_id: str = Header()
):

    with lock:

        r = owned(req.rental_id, x_customer_id)
        new_date = None

        if req.action == "extension":

            if r["status"] != "active" or not 1 <= req.days <= 7:
                raise HTTPException(
                    409, "Extension not eligible"
                )

            cost = req.days * r["daily_rate"]

            new_date = str(
                date.fromisoformat(r["return_date"])
                + timedelta(days=req.days)
            )

        else:

            if r["status"] != "reserved" or req.days != 0:
                raise HTTPException(
                    409, "Cancellation not eligible"
                )

            cost = 25

        q = Quote(
            quote_id=str(uuid4()),
            rental_id=req.rental_id,
            action=req.action,
            days=req.days,
            cost=cost,
            new_return_date=new_date
        )

        quotes[q.quote_id] = (
            x_customer_id,
            q,
            dict(r),
            time.monotonic() + QUOTE_EXPIRY_SECONDS
        )

        return q


# Endpoint 3: Commit a confirmed transaction
@app.post(
    "/quotes/{quote_id}/commit",
    response_model=CommitResult
)
def commit(
    quote_id: str,
    x_customer_id: str = Header()
):

    with lock:

        entry = quotes.get(quote_id)

        if not entry or entry[0] != x_customer_id:
            raise HTTPException(404, "Quote not found")

        # Idempotency protection
        if quote_id in results:
            return results[quote_id]

        _, q, snapshot, expires = entry

        # Quote expiration validation
        if time.monotonic() >= expires:
            raise HTTPException(410, "Quote expired")

        r = owned(q.rental_id, x_customer_id)

        # Prevent committing a stale quote
        if r != snapshot:
            raise HTTPException(
                409,
                "Rental changed; obtain a new quote"
            )

        # Execute the transaction
        if q.action == "extension":
            r["return_date"] = q.new_return_date

        else:
            r["status"] = "cancelled"

        result = CommitResult(
            status="success",
            rental_id=q.rental_id,
            action=q.action,
            cost=q.cost
        )

        results[quote_id] = result

        logger.info(
            "transaction committed action=%s",
            q.action
        )

        return result


# Endpoint 4: Check transaction status
@app.get("/quotes/{quote_id}/status")
def status(
    quote_id: str,
    x_customer_id: str = Header()
):

    with lock:

        entry = quotes.get(quote_id)

        if not entry or entry[0] != x_customer_id:
            raise HTTPException(404, "Quote not found")

        if quote_id in results:
            return {
                "status": "success",
                "result": results[quote_id]
            }

        return {
            "status": (
                "expired"
                if time.monotonic() >= entry[3]
                else "pending"
            )
        }