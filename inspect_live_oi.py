"""Print a read-only, current broker OI calculation for a stock or index."""
import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi.encoders import jsonable_encoder

from api.upstox_client import UpstoxClient
from services.instruments import download_derivative_instruments, nearest_index_future, nearest_stock_future, resolve_index, resolve_stock
from services.live_oi import live_futures_state
from services.market_calendar import refresh_market_calendar
from services.market_session import now_ist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--symbol', default='SAGILITY')
    parser.add_argument('--kind', choices=['stock', 'index'], default='stock')
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name('.env'))
    client = UpstoxClient(os.environ['UPSTOX_ACCESS_TOKEN'])
    refresh_market_calendar(client)
    master = download_derivative_instruments()
    underlying = resolve_index(args.symbol) if args.kind == 'index' else resolve_stock(master, args.symbol)
    future = nearest_index_future(master, args.symbol) if args.kind == 'index' else nearest_stock_future(master, args.symbol)
    print(json.dumps(jsonable_encoder(live_futures_state(client, underlying, future, now_ist())), indent=2))


if __name__ == '__main__':
    main()
