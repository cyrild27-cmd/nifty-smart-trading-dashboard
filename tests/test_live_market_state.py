from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import pytest
from live_market_state import apply_ltp_tick

IST=ZoneInfo("Asia/Kolkata")

def test_tick_creates_and_updates_same_bucket_without_fake_volume():
    t=datetime(2026,12,28,9,16,tzinfo=IST)
    df=apply_ltp_tick(pd.DataFrame(),{"ltp":100,"ltt":int(t.timestamp()*1000)},5,t)
    df=apply_ltp_tick(df,{"ltp":103,"ltt":int((t.replace(second=30)).timestamp()*1000)},5,t)
    assert len(df)==1
    assert df.iloc[0].open==100
    assert df.iloc[0].high==103
    assert df.iloc[0].low==100
    assert df.iloc[0].close==103
    assert pd.isna(df.iloc[0].volume)

def test_tick_starts_new_bucket():
    t=datetime(2026,12,28,9,16,tzinfo=IST)
    df=apply_ltp_tick(pd.DataFrame(),{"ltp":100},5,t)
    df=apply_ltp_tick(df,{"ltp":101},5,t.replace(minute=21))
    assert len(df)==2

def test_invalid_tick_fails_closed():
    with pytest.raises(ValueError):
        apply_ltp_tick(pd.DataFrame(),{"ltp":0},5,datetime.now(IST))
