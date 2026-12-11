from datetime import date

import pandas as pd

from get_portfolio.sources.base import history_is_sufficient, normalize_ohlcv
from get_portfolio.sources.chain import SOURCE_ORDER


def test_us_hk_fall_back_order():
    assert SOURCE_ORDER["US"][0] == "akshare"
    assert "eastmoney" in SOURCE_ORDER["US"]
    assert "nasdaq" in SOURCE_ORDER["US"]
    assert SOURCE_ORDER["US"].index("eastmoney") < SOURCE_ORDER["US"].index("yfinance")
    assert SOURCE_ORDER["HK"][0] == "akshare"
    assert SOURCE_ORDER["HK"][1] == "eastmoney"
    assert "tencent" in SOURCE_ORDER["HK"]
    assert SOURCE_ORDER["CN"][0] == "akshare"
    assert "eastmoney" in SOURCE_ORDER["CN"]
    assert "stooq" not in SOURCE_ORDER["CN"]


def test_history_sufficiency_rejects_short_or_future_only():
    as_of = date(2026, 11, 20)
    short = pd.DataFrame({
        "date": pd.bdate_range("2026-11-10", periods=5),
        "close": [1, 2, 3, 4, 5],
        "volume": [10] * 5,
    })
    ok, reason = history_is_sufficient(short, as_of, min_trading_days=61)
    assert not ok and "only" in reason

    future = pd.DataFrame({
        "date": [pd.Timestamp("2026-11-27")],
        "close": [1.0],
        "volume": [10],
    })
    ok, reason = history_is_sufficient(future, as_of, min_trading_days=1)
    assert not ok and "no bars" in reason


def test_normalize_chinese_columns():
    raw = pd.DataFrame({
        "日期": ["2026-11-20"],
        "收盘": [10.5],
        "成交量": [1000],
    })
    out = normalize_ohlcv(raw)
    assert list(out.columns[:3]) == ["date", "close", "volume"]
    assert float(out.iloc[0]["close"]) == 10.5


def test_tx_old_schema_lots_converted_to_shares():
    import numpy as np
    from get_portfolio.sources.base import ensure_share_volume

    n = 20
    dates = pd.bdate_range("2026-10-01", periods=n)
    lots = np.full(n, 57_515.0)
    close = np.full(n, 1400.0)
    # Old TX schema: only amount (= volume in 手), no volume column.
    hist = pd.DataFrame({"date": dates, "close": close, "amount": lots})
    out, notes = ensure_share_volume(
        hist,
        market="CN",
        source="akshare.stock_zh_a_hist_tx (unadjusted)",
        symbol="600519",
        adjust="unadjusted",
    )
    assert abs(float(out["volume"].iloc[-1]) - 5_751_500.0) < 1e-6
    assert out["volume_unit"].iloc[0] == "shares"
    assert out["amount"].isna().all()
    assert any("TX old-schema amount treated as volume" in n for n in notes)
    assert any("Never used amount/close" in n for n in notes)
    # Must not equal amount/close.
    assert abs(float(out["volume"].iloc[-1]) - float(lots[-1] / close[-1])) > 1.0


def test_tx_old_schema_star_already_shares():
    import numpy as np
    from get_portfolio.sources.base import ensure_share_volume

    n = 20
    dates = pd.bdate_range("2026-10-01", periods=n)
    shares = np.full(n, 47_300_269.0)
    close = np.full(n, 128.0)
    hist = pd.DataFrame({"date": dates, "close": close, "amount": shares})
    out, notes = ensure_share_volume(
        hist,
        market="CN",
        source="akshare.stock_zh_a_hist_tx (unadjusted)",
        symbol="688981",
        adjust="unadjusted",
    )
    assert abs(float(out["volume"].median()) - 47_300_269.0) < 1e-6
    assert any("STAR shares" in n for n in notes)


def test_tx_poisoned_cache_repaired_on_read():
    import numpy as np
    from get_portfolio.sources.base import ensure_share_volume

    n = 20
    dates = pd.bdate_range("2026-10-01", periods=n)
    lots = np.full(n, 1_286_345.0)
    close = np.full(n, 4.01)
    poisoned = lots / close
    hist = pd.DataFrame(
        {
            "date": dates,
            "close": close,
            "amount": lots,
            "volume": poisoned,
            "volume_unit": "shares",
        }
    )
    prior = [
        "akshare.stock_zh_a_hist_tx (unadjusted): volume was missing; "
        "inferred as amount/close (columns amount/close). Treat ADV as approximate."
    ]
    out, notes = ensure_share_volume(
        hist,
        market="CN",
        source="akshare.stock_zh_a_hist_tx (unadjusted)",
        symbol="600930",
        prior_notes=prior,
        adjust="unadjusted",
    )
    assert abs(float(out["volume"].iloc[-1]) - lots[-1] * 100.0) < 1e-6
    assert out["amount"].isna().all()
    # Second pass must be idempotent (amount cleared; volume already shares).
    out2, notes2 = ensure_share_volume(
        out,
        market="CN",
        source="akshare.stock_zh_a_hist_tx (unadjusted)",
        symbol="600930",
        prior_notes=prior + notes,
        adjust="unadjusted",
    )
    assert np.allclose(out2["volume"].to_numpy(), out["volume"].to_numpy(), equal_nan=True)


def test_tx_idempotent_when_metrics_second_pass_uses_adv_label():
    import numpy as np
    from get_portfolio.metrics import average_daily_share_volume
    from get_portfolio.sources.base import ensure_share_volume

    n = 25
    dates = pd.bdate_range("2026-10-01", periods=n)
    lots = np.full(n, 50_000.0)
    close = np.full(n, 10.0)
    hist = pd.DataFrame({"date": dates, "close": close, "amount": lots})
    fixed, _ = ensure_share_volume(
        hist,
        market="CN",
        source="akshare.stock_zh_a_hist_tx (unadjusted)",
        symbol="000001",
    )
    # metrics.py second pass labels source as ADV only — must not undo the fix.
    adv = average_daily_share_volume(fixed, dates[-1].date(), 20)
    assert abs(adv - 5_000_000.0) < 1e-6


def test_sina_share_series_and_turnover_inference_unchanged():
    import numpy as np
    from get_portfolio.sources.base import ensure_share_volume

    n = 20
    dates = pd.bdate_range("2026-10-01", periods=n)
    close = np.full(n, 8.0)
    shares = np.full(n, 1_000.0)
    amount = shares * close  # true turnover
    # Sina-like: volume already shares + turnover amount.
    sina = pd.DataFrame(
        {"date": dates, "close": close, "volume": shares, "amount": amount}
    )
    out, notes = ensure_share_volume(
        sina, market="CN", source="akshare.stock_zh_a_hist_sina (unadjusted)", symbol="600519"
    )
    assert abs(float(out["volume"].median()) - 1_000.0) < 1e-9
    assert not any("TX old-schema" in n for n in notes)

    # Non-TX missing volume still infers amount/close.
    missing = pd.DataFrame({"date": dates, "close": close, "成交额": amount})
    out2, notes2 = ensure_share_volume(missing, market="CN", source="ADV")
    assert abs(float(out2["volume"].median()) - 1_000.0) < 1e-9
    assert any("inferred as amount/close" in n for n in notes2)


def test_tx_refuses_amount_over_close_without_symbol():
    import numpy as np
    import pytest
    from get_portfolio.sources.base import HistoryError, ensure_share_volume

    n = 10
    dates = pd.bdate_range("2026-10-01", periods=n)
    hist = pd.DataFrame(
        {"date": dates, "close": np.full(n, 10.0), "amount": np.full(n, 1000.0)}
    )
    with pytest.raises(HistoryError, match="symbol"):
        ensure_share_volume(
            hist,
            market="CN",
            source="akshare.stock_zh_a_hist_tx (unadjusted)",
        )
