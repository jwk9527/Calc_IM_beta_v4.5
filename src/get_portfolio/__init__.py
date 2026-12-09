"""get_portfolio: data layer for the IM book.

Separated concerns in v4.1:
  (a) live fetch adapters + 180-day metric derivation (engine / fetch / sources)
  (b) concise Excel portfolio-list read/write (portfolio_excel) — no lookback bars
  (c) unified PortfolioResult consumed by M1/M2 and Qty tweaks (no API calls)
"""

from get_portfolio.engine import build_portfolio
from get_portfolio.models import PortfolioResult, PositionInput
from get_portfolio.portfolio_excel import (
    portfolio_excel_bytes,
    read_portfolio_excel,
    write_portfolio_excel,
)
from get_portfolio.rebuild import rebuild_portfolio_from_quantities
from get_portfolio.tickers import parse_ticker

__all__ = [
    "build_portfolio",
    "rebuild_portfolio_from_quantities",
    "PortfolioResult",
    "PositionInput",
    "parse_ticker",
    "read_portfolio_excel",
    "write_portfolio_excel",
    "portfolio_excel_bytes",
]
