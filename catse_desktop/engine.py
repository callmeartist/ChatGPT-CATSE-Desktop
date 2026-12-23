"""CATSE v3.0 research engine. Causal trailing features; no forward-filled data."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score, balanced_accuracy_score, brier_score_loss, log_loss
SYMBOLS=("NQ","ES","YM")
HORIZONS=(5,15,30)
def _norm_col(x): return str(x).strip().lower().replace("_"," ")
def load_market(path,symbol):
 raw=pd.read_csv(path); cols={_norm_col(c):c for c in raw.columns}
 tcol=next((cols[k] for k in ("time (utc)","timestamp utc","utc time","datetime utc","time","timestamp","datetime","date") if k in cols),None)
 if tcol is None: raise ValueError(f"{symbol}: timestamp column missing")
 def pick(keys): return next((cols[k] for k in keys if k in cols),None)
 mapping={"open":("open","o"),"high":("high","h"),"low":("low","l"),"close":("close","c","last"),"volume":("volume","vol","v")}
 found={k:pick(v) for k,v in mapping.items()}; missing=[k for k,v in found.items() if v is None]
 if missing: raise ValueError(f"{symbol}: missing {missing}")
 d=pd.DataFrame({"time":pd.to_datetime(raw[tcol],errors="coerce",utc=True)})
 for k,c in found.items(): d[k]=pd.to_numeric(raw[c],errors="coerce")
 audit={"Symbol":symbol,"Input rows":len(d),"Bad timestamps":int(d.time.isna().sum())}
 d=d.dropna(subset=["time"]).sort_values("time"); audit["Duplicate timestamps"]=int(d.time.duplicated().sum())
 d=d.drop_duplicates("time",keep="last").set_index("time")
 audit["Missing OHLCV rows"]=int(d[list(mapping)].isna().any(axis=1).sum())
 audit["Invalid OHLC rows"]=int(((d.high<d[["open","close","low"]].max(axis=1))|(d.low>d[["open","close","high"]].min(axis=1))).sum())
 audit["Negative volume"]=int((d.volume<0).sum())
 d=d.replace([np.inf,-np.inf],np.nan).dropna(subset=["open","high","low","close","volume"])
 d=d[(d.close>0)&(d.open>0)&(d.high>0)&(d.low>0)]
 audit["Usable rows"]=len(d); audit["Start UTC"]=str(d.index.min()) if len(d) else "n/a"; audit["End UTC"]=str(d.index.max()) if len(d) else "n/a"
 return d,audit
def align_markets(paths):
 markets={}; audits=[]
 for s in SYMBOLS:
  d,a=load_market(paths[s],s); markets[s]=d; audits.append(a)
 closes=pd.concat({s:d.close.rename(s) for s,d in markets.items()},axis=1,join="inner").dropna().sort_index()
 if len(closes)<300: raise ValueError(f"Only {len(closes)} exact common timestamps; v3 requires at least 300.")
 return markets,closes,audits
def _signature3(path):
 """Truncated level-1/2/3 signature of a 3D piecewise-linear path."""
 s1=np.zeros(3); s2=np.zeros((3,3)); s3=np.zeros((3,3,3))
 for dx in path:
  old1=s1.copy(); old2=s2.copy()
  s3+=np.einsum("ij,k->ijk",old2,dx)+0.5*np.einsum("i,j,k->ijk",old1,dx,dx)+np.einsum("i,j,k->ijk",dx,dx,dx)/6.0
  s2+=np.outer(old1,dx)+0.5*np.outer(dx,dx); s1+=dx
 return np.concatenate([s1,s2.ravel(),s3.ravel()])
def build_features(closes,window=20,stride=1):
 r=np.log(closes).diff(); vol=r.rolling(window,min_periods=window).std().replace(0,np.nan); z=r/vol
 feats=[]; idx=[]; arr=z.to_numpy()
 for i in range(window,len(r),stride):
  block=arr[i-window:i]
  if not np.isfinite(block).all(): continue
  feats.append(_signature3(block)); idx.append(r.index[i])
 sigcols=["sig1_"+s for s in SYMBOLS]+[f"sig2_{a}{b}" for a in SYMBOLS for b in SYMBOLS]+[f"sig3_{a}{b}{c}" for a in SYMBOLS for b in SYMBOLS for c in SYMBOLS]
 signature=pd.DataFrame(feats,index=pd.DatetimeIndex(idx),columns=sigcols)
 base=pd.DataFrame(index=signature.index)
 for s in SYMBOLS:
  for lag in (0,1,2,3,5): base[f"{s}_r{lag}"]=r[s].shift(lag).reindex(base.index)
  base[f"{s}_vol20"]=r[s].rolling(20).std().reindex(base.index)
 corr=r.rolling(20).corr(r.NQ)
 for s in ("ES","YM"): base[f"corr_{s}_NQ"]=corr[s].reindex(base.index)
 area=pd.DataFrame(index=signature.index)
 for a,b in (("NQ","ES"),("NQ","YM"),("ES","YM")): area[f"area_{a}_{b}"]=signature[f"sig2_{a}{b}"]-signature[f"sig2_{b}{a}"]
 full=pd.concat([base,signature,area],axis=1).replace([np.inf,-np.inf],np.nan)
 return r,base,signature,area,full
def _bh(pvalues):
 p=np.asarray(pvalues,float); n=len(p); order=np.argsort(p); q=np.empty(n)
 ranked=np.minimum.accumulate((p[order]*n/(np.arange(n)+1))[::-1])[::-1]; q[order]=np.minimum(ranked,1.0)
 return q
def _block_bootstrap(values,reps=400,block=10,seed=7):
 x=np.asarray(values,float); x=x[np.isfinite(x)]
 if len(x)<20:return (np.nan,np.nan)
 rng=np.random.default_rng(seed); out=[]; n=len(x)
 for _ in range(reps):
  sample=[]
  while len(sample)<n:
   start=int(rng.integers(0,n)); sample.extend(x[(start+np.arange(block))%n])
  out.append(np.mean(sample[:n]))
 return tuple(np.quantile(out,[.025,.975]))
def _permutation_p(y,pred,reps=200,seed=11):
 y=np.asarray(y); pred=np.asarray(pred); obs=abs(np.mean((pred-.5)*(y-.5)))
 rng=np.random.default_rng(seed); n=len(y); count=0
 for _ in range(reps):
  shift=int(rng.integers(max(1,n//5),max(2,4*n//5))); yp=np.roll(y,shift)
  count+=abs(np.mean((pred-.5)*(yp-.5)))>=obs
 return (count+1)/(reps+1)
def run_validation(closes,horizons=HORIZONS,window=20,stride=1,folds=5,cost_bps=1.0):
 r,base,sig,area,full=build_features(closes,window,stride); results=[]; predictions={}
 for h in horizons:
  fwd=np.log(closes.NQ.shift(-h)/closes.NQ).reindex(full.index); y=(fwd>0).astype(float)
  valid=fwd.notna()&full.notna().all(axis=1)
  Xsets={"NQ-only baseline":base[[c for c in base if c.startswith("NQ_")]],"Cross-asset baseline":base,"CATSE signature":full}
  for model_name,X0 in Xsets.items():
   X=X0.loc[valid]; yy=y.loc[valid].astype(int); fr=fwd.loc[valid]; n=len(X)
   if n<300: results.append({"Horizon":h,"Model":model_name,"Samples":n,"Status":"Insufficient rows"}); continue
   test_size=max(30,n//(folds+1)); preds=[]; actual=[]; freturns=[]; times=[]; first=max(100,n-folds*test_size)
   for k in range(folds):
    start=first+k*test_size; end=min(n,start+test_size); train_end=max(0,start-h)
    if end<=start or train_end<100: continue
    model=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1500,C=.2,class_weight="balanced"))
    model.fit(X.iloc[:train_end],yy.iloc[:train_end]); p=model.predict_proba(X.iloc[start:end])[:,1]
    preds.extend(p); actual.extend(yy.iloc[start:end]); freturns.extend(fr.iloc[start:end]); times.extend(X.index[start:end])
   if len(preds)<50: results.append({"Horizon":h,"Model":model_name,"Samples":n,"Status":"Insufficient walk-forward folds"}); continue
   pp=np.asarray(preds); ya=np.asarray(actual,dtype=int); rr=np.asarray(freturns); cls=(pp>=.5).astype(int)
   signed=np.where(cls==1,1.0,-1.0)*rr-cost_bps/10000.0; lo,hi=_block_bootstrap(signed)
   perm=_permutation_p(ya,pp); auc=roc_auc_score(ya,pp) if len(np.unique(ya))>1 else np.nan
   results.append({"Horizon":h,"Model":model_name,"Samples":n,"OOS predictions":len(pp),"AUC":auc,
    "Balanced accuracy":balanced_accuracy_score(ya,cls),"Brier":brier_score_loss(ya,pp),"Log loss":log_loss(ya,pp,labels=[0,1]),
    "Mean directional return (bps)":float(np.mean(signed)*10000),"Block bootstrap 95% low (bps)":lo*10000,
    "Block bootstrap 95% high (bps)":hi*10000,"Circular-shift p":perm,"Status":"Exploratory OOS"})
   predictions[(h,model_name)]={"time":times,"y":ya.tolist(),"probability":pp.tolist(),"net_proxy":signed.tolist()}
 pidx=[i for i,x in enumerate(results) if "Circular-shift p" in x]
 if pidx:
  for i,q in zip(pidx,_bh([results[i]["Circular-shift p"] for i in pidx])): results[i]["FDR q"]=float(q)
 return results,predictions,{"feature_count":full.shape[1],"signature_dimensions":39,"aligned_bars":len(closes),"feature_rows":len(full),"window":window,"stride":stride}
def descriptive_analysis(closes):
 r=np.log(closes).diff().dropna(); corr=r.corr(); rows=[]
 for a,b in (("NQ","ES"),("NQ","YM"),("ES","YM")):
  scan=[]
  for lag in range(-5,6):
   x=r[a]; y=r[b]
   if lag>0: xx,yy=x.iloc[:-lag],y.iloc[lag:]
   elif lag<0: xx,yy=x.iloc[-lag:],y.iloc[:lag]
   else: xx,yy=x,y
   scan.append((lag,float(xx.corr(yy))))
  best=max(scan,key=lambda q:abs(q[1]) if np.isfinite(q[1]) else -1)
  rows.append({"Pair":f"{a}/{b}","Best lag (bars)":best[0],"Correlation":best[1]})
 return corr,rows
