import numpy as np
import pandas as pd
from catse_desktop.engine import _signature3,_bh,build_features
def test_signature_straight_line():
 s=_signature3(np.array([[1.,0.,0.],[1.,0.,0.]]))
 assert np.allclose(s[:3],[2,0,0])
 assert np.isclose(s[3],2.0)
def test_bh_monotonic():
 q=_bh([.01,.04,.03,.8]); assert q[0]<=q[2]<=q[1] and q[3]==.8
def test_features():
 ix=pd.date_range("2025-01-01",periods=100,freq="min",tz="UTC"); rng=np.random.default_rng(2)
 c=pd.DataFrame({s:100*np.exp(np.cumsum(rng.normal(0,.001,100))) for s in ("NQ","ES","YM")},index=ix)
 r,b,s,a,f=build_features(c,window=10,stride=2)
 assert len(f)>0 and "area_NQ_ES" in f.columns and len(s.columns)==39
