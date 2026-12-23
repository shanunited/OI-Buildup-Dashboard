"""Read-only live Upstox/PostgreSQL parity check for the FastAPI routes."""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

from dotenv import load_dotenv
from fastapi.encoders import jsonable_encoder
from fastapi.testclient import TestClient

from api.server import app, get_upstox_client, require_dashboard_login
from api.upstox_client import UpstoxClient
from database.connection import session_scope
from services.historical_oi import get_futures_daily_change_series, get_options_daily_change_series
from services.market_session import now_ist
from services.oi_analysis import select_around_atm, to_dataframe


class RecordingClient(UpstoxClient):
    def ltp(self, instrument_key: str) -> float:
        self.last_spot = super().ltp(instrument_key)
        return self.last_spot

    def option_chain(self, instrument_key: str, expiry_date: str) -> list[dict]:
        self.last_chain = super().option_chain(instrument_key, expiry_date)
        return self.last_chain


def main() -> None:
    load_dotenv()
    client = RecordingClient(os.environ["UPSTOX_ACCESS_TOKEN"])
    # Only this in-process test client skips the password check. No server is opened.
    app.dependency_overrides[require_dashboard_login] = lambda: None
    app.dependency_overrides[get_upstox_client] = lambda: client
    try:
        with TestClient(app) as http:
            choices_response = http.get("/api/expiries", params={"kind": "index", "symbol": "NIFTY 50"})
            choices_response.raise_for_status()
            expiry = choices_response.json()["expiries"][0]
            overview_response = http.get("/api/market/overview", params={
                "kind": "index", "symbol": "NIFTY 50", "expiry": expiry, "strikes": 7,
            })
            overview_response.raise_for_status()
            overview = overview_response.json()
            frame, atm = select_around_atm(to_dataframe(client.last_chain), client.last_spot, 3)
            expected_rows = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
            assert overview["rows"] == expected_rows and overview["atm"] == atm
            strikes = [row["strike_price"] for row in overview["rows"]]
            today = now_ist().date()
            history_response = http.get("/api/history", params={
                "symbol": "NIFTY 50", "expiry": expiry, "trading_date": today.isoformat(),
                "sampling_minutes": 5, "strikes": strikes,
            })
            history_response.raise_for_status()
            history = history_response.json()
            with session_scope() as session:
                futures = get_futures_daily_change_series(session, "NIFTY 50", today, 5)
                options = get_options_daily_change_series(session, "NIFTY 50", today, date.fromisoformat(expiry), strikes, 5)
            assert history["futures"] == jsonable_encoder(futures)
            for side in ("CE", "PE"):
                for strike, points in options[side].items():
                    assert history["options"][side][format(strike.normalize(), "f")] == jsonable_encoder(points)
            assert history["futures"], "No PostgreSQL futures snapshots exist for NIFTY 50 today."
            option_points = sum(len(points) for side in history["options"].values() for points in side.values())
            assert option_points, "No PostgreSQL option snapshots exist for the selected strikes today."
            print(f"PASS: live Upstox NIFTY 50 {expiry}, {len(overview['rows'])} option rows")
            print(f"PASS: PostgreSQL {len(history['futures'])} futures and {option_points} option history points")
            print("PASS: API values match the existing Streamlit data services")
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    main()
