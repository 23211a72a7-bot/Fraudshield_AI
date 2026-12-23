"""Local-only dashboard for synthetic payment investigations."""

import hashlib
import json
from contextlib import asynccontextmanager, closing
from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agents.pattern_agent import MODEL_PATH, load_model
from history import ROOT, connect
from models.train_model import dataset, transactions, warm_history
from pipeline import score_batch
from schema import Payment
from utils.simulator import DATA_PATH, generate_transactions

ASSETS = ROOT / "dashboard"
DEMO_DB = ROOT / "data/reports/demo.sqlite3"


def seed(db, bundle):
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS demo (version TEXT, cursor INTEGER)")
    signature = hashlib.sha256(MODEL_PATH.read_bytes()).hexdigest()
    if hashlib.sha256(DATA_PATH.read_bytes()).hexdigest() != bundle["dataset_hash"]:
        raise RuntimeError(
            "Dataset has changed. Retrain with python -m models.train_model."
        )
    existing = db.execute("SELECT version FROM demo").fetchone()
    if existing:
        if existing[0] != signature:
            raise RuntimeError("Archive demo.sqlite3 before starting with a new model.")
        return
    if db.execute("SELECT 1 FROM events LIMIT 1").fetchone():
        raise RuntimeError("Use a dedicated empty demo database.")
    frame, split = dataset()
    warm_history(db, frame.iloc[:split])
    score_batch(db, transactions(frame.iloc[split:]), bundle)
    db.execute("INSERT INTO demo VALUES (?,0)", (signature,))


def summary(report):
    tx = report["transaction"]
    return [
        tx["transaction_id"],
        tx["timestamp"],
        tx["customer_id"],
        tx["device_id"],
        tx["amount"],
        tx["transaction_type"],
        tx["location"],
        report["risk"]["risk_score"],
        report["response"]["action"],
        report["network"]["connected_accounts"],
    ]


def create_app(path=DEMO_DB):
    @asynccontextmanager
    async def lifespan(app):
        bundle = load_model()
        with closing(connect(path)) as db, db:
            seed(db, bundle)
        app.state.bundle = bundle
        # Separate synthetic events in the following 60 days. No labels enter scoring.
        app.state.replay = transactions(generate_transactions(seed=83).iloc[:1000])
        yield

    web = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    web.add_middleware(GZipMiddleware, minimum_size=1024)
    web.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    web.mount("/assets", StaticFiles(directory=ASSETS), name="assets")

    @web.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST" and request.headers.get("x-fraudshield") != "demo":
            return JSONResponse({"detail": "Use the local dashboard."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; object-src 'none'"
        )
        return response

    @web.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        # Avoid echoing raw inputs, which may include non-finite numbers.
        errors = [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @web.get("/")
    def index():
        return FileResponse(ASSETS / "index.html")

    @web.get("/api/activity")
    def activity():
        with closing(connect(path)) as db:
            db.execute("BEGIN")
            rows = [
                summary(json.loads(row[0]))
                for row in db.execute(
                    "SELECT report FROM events WHERE report IS NOT NULL ORDER BY ts DESC, rowid DESC"
                )
            ]
            cursor = db.execute("SELECT cursor FROM demo").fetchone()[0]
        bundle = web.state.bundle
        return {
            "rows": rows,
            "remaining": len(web.state.replay) - cursor,
            "metrics": bundle["metrics"],
            "train_size": bundle["train_size"],
            "version": bundle["version"],
        }

    @web.get("/api/reports/{tx_id}")
    def detail(tx_id: str):
        with closing(connect(path)) as db:
            row = db.execute(
                "SELECT report FROM events WHERE id=?", (tx_id,)
            ).fetchone()
        if not row or not row[0]:
            raise HTTPException(404, "Report not found")
        return json.loads(row[0])

    def add(payment=None):
        with closing(connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute("SELECT cursor FROM demo").fetchone()[0]
            latest = db.execute("SELECT max(ts) FROM events").fetchone()[0]
            when = datetime.fromisoformat(latest) + timedelta(seconds=1)
            if payment is None:
                if cursor >= len(web.state.replay):
                    raise HTTPException(409, "Replay complete")
                event = web.state.replay[cursor].copy()
                when = max(
                    when,
                    datetime.fromisoformat(event["timestamp"]) + timedelta(days=60),
                )
                db.execute("UPDATE demo SET cursor=cursor+1")
                cursor += 1
            else:
                event = payment.model_dump()
            event.update(
                timestamp=when.isoformat(),
                transaction_id="SIM" + uuid4().hex[:10].upper(),
            )
            report = score_batch(db, [event], web.state.bundle)[0]
        return {
            "row": summary(report),
            "report": report,
            "remaining": len(web.state.replay) - cursor,
        }

    @web.post("/api/analyze")
    def analyze(payment: Payment):
        return add(payment)

    @web.post("/api/replay")
    def replay():
        return add()

    return web


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8501)
