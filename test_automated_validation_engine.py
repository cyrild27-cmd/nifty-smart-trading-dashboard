import pandas as pd
from automated_validation_engine import validate_candles, validate_futures_result


def sample():
    return pd.DataFrame({"time":pd.date_range("2026-12-09 13:10", periods=3, freq="5min", tz="Asia/Kolkata"),"open":[100,101,102],"high":[102,103,104],"low":[99,100,101],"close":[101,102,103],"volume":[10,11,12],"oi":[1000,1010,1020]})


def test_index_volume_not_required():
    d=sample().drop(columns=["volume","oi"])
    r=validate_candles(d,"index",now="2026-12-09 13:30+05:30")
    assert r["status"] == "GREEN"
    assert not r["warnings"]
    assert any("volume and VWAP are optional" in item for item in r["checks"])


def test_bad_ohlc_is_red():
    d=sample(); d.loc[1,"high"]=90
    assert validate_candles(d,"futures",now="2026-12-09 13:30+05:30")["status"] == "RED"


def test_futures_direction_and_vwap_checks():
    d=sample()
    result={"price":102,"vwap":101,"volume":11,"oi":1010,"price_change":-1,"oi_change":5,"market_signal":"SHORT BUILD-UP","vwap_position":"BELOW VWAP","candles":d}
    r=validate_futures_result(result,now="2026-12-09 13:30+05:30")
    assert any("VWAP position mismatch" in x for x in r["issues"])
    assert r["status"] == "RED"
