import sys, traceback
from pathlib import Path
import numpy as np
import pandas as pd
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import *

APP_NAME = "ChatGPT CATSE Desktop"

def _key(x):
    return str(x).strip().lower().replace("_", " ")

def load_csv(path, symbol):
    raw = pd.read_csv(path)
    cols = {_key(c): c for c in raw.columns}
    tcol = next((cols[k] for k in ("time (utc)", "timestamp utc", "utc time", "datetime utc", "time", "timestamp", "datetime", "date") if k in cols), None)
    if tcol is None:
        raise ValueError(f"{symbol}: timestamp column not found (expected 'time (UTC)' or 'time').")
    def pick(names):
        return next((cols[n] for n in names if n in cols), None)
    names = {k: pick(v) for k,v in {
        "open":["open","o"], "high":["high","h"], "low":["low","l"],
        "close":["close","c","last"], "volume":["volume","vol","v"]
    }.items()}
    miss=[k for k,v in names.items() if v is None]
    if miss: raise ValueError(f"{symbol}: missing columns: {', '.join(miss)}")
    out=pd.DataFrame({"time":pd.to_datetime(raw[tcol], errors="coerce", utc=True)})
    for k,c in names.items(): out[k]=pd.to_numeric(raw[c], errors="coerce")
    total=len(out); badtime=int(out.time.isna().sum())
    out=out.dropna(subset=["time"]).sort_values("time")
    dup=int(out.time.duplicated().sum())
    out=out.drop_duplicates("time",keep="last").set_index("time")
    invalid=int(((out.high < out[["open","close","low"]].max(axis=1)) |
                 (out.low > out[["open","close","high"]].min(axis=1))).sum())
    bad=int(out[["open","high","low","close","volume"]].isna().any(axis=1).sum())
    neg=int((out.volume<0).sum())
    audit={"Symbol":symbol,"Input rows":total,"Usable rows":len(out),"Bad timestamps":badtime,
           "Duplicates removed":dup,"Rows with missing OHLCV":bad,"Invalid OHLC":invalid,
           "Negative volume":neg,"Start UTC":str(out.index.min()),"End UTC":str(out.index.max())}
    return out,audit

def corr(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    if len(a)<3 or np.std(a)==0 or np.std(b)==0:return np.nan
    return float(np.corrcoef(a,b)[0,1])

def signed_area(x,y):
    dx=np.diff(x); dy=np.diff(y)
    if len(dx)<2:return 0.0
    X=np.cumsum(dx); Y=np.cumsum(dy)
    return float(0.5*np.sum(X[:-1]*dy[1:]-Y[:-1]*dx[1:]))

def analyze(paths, cost, horizons):
    markets={}; audits=[]
    for s,p in paths.items():
        d,a=load_csv(p,s); markets[s]=d; audits.append(a)
    closes=pd.concat({s:d.close for s,d in markets.items()},axis=1,join="inner").dropna()
    if len(closes)<100: raise ValueError(f"Only {len(closes)} exact common timestamps; need at least 100.")
    ret=np.log(closes).diff().dropna()
    lines=["CHATGPT CATSE DESKTOP — EXPLORATORY RESEARCH REPORT",
           "NOT A VALIDATED TRADING EDGE OR TRADE SIGNAL",
           f"Aligned bars: {len(closes):,}",
           f"Window UTC: {closes.index.min()} to {closes.index.max()}",
           f"Assumed round-trip cost: {cost:.2f} bps (not applied to descriptive statistics)",
           "\n1. RETURN CORRELATION",ret.corr().round(4).to_string(),
           "\n2. LEAD/LAG SCAN (±5 bars; exploratory, multiple-testing risk)"]
    pairs=[("NQ","ES"),("NQ","YM"),("ES","YM")]
    for a,b in pairs:
        vals=[]
        for lag in range(-5,6):
            if lag>0:x,y=ret[a].iloc[:-lag],ret[b].iloc[lag:]
            elif lag<0:x,y=ret[a].iloc[-lag:],ret[b].iloc[:lag]
            else:x,y=ret[a],ret[b]
            vals.append((lag,corr(x,y)))
        best=max((v for v in vals if np.isfinite(v[1])),key=lambda v:abs(v[1]),default=None)
        if best: lines.append(f"{a} vs {b}: strongest absolute correlation at lag {best[0]} bars = {best[1]:.5f}")
    lines.append("\n3. NORMALIZED CUMULATIVE-PATH SIGNED-AREA PROXY")
    for a,b in pairs:
        x,y=ret[a].to_numpy(),ret[b].to_numpy()
        sx,sy=np.std(x),np.std(y)
        if sx>0 and sy>0:
            area=signed_area(np.cumsum(x/sx),np.cumsum(y/sy))
            lines.append(f"{a} → {b}: {area:.6f}")
    lines.append("\n4. CURRENT CROSS-ASSET RETURN VS NQ FORWARD RETURN")
    for h in horizons:
        future=ret.NQ.shift(-h).dropna()
        for s in ("ES","YM"):
            x=ret[s].iloc[:len(future)]
            c=corr(x,future)
            lines.append(f"{s} vs NQ forward {h} bars: {c:.5f}" if np.isfinite(c) else f"{s} vs NQ forward {h}: unavailable")
    lines += ["\n5. LIMITATIONS",
      "- Exact timestamp intersection; no forward-fill. Missing/session gaps can remove observations.",
      "- Horizons are bars, not minutes unless inputs are 1-minute bars.",
      "- Lead/lag scan is exploratory and needs walk-forward confirmation and multiple-testing correction.",
      "- No purged walk-forward model, bootstrap/permutation inference, FDR, execution/slippage simulation or roll adjustment.",
      "- Descriptive association is not causation and is not proof of profitability."]
    return audits,lines,closes

class Job(QThread):
    finished_ok=Signal(object); failed=Signal(str)
    def __init__(self,paths,cost,horizons):
        super().__init__(); self.paths=paths; self.cost=cost; self.horizons=horizons
    def run(self):
        try:self.finished_ok.emit(analyze(self.paths,self.cost,self.horizons))
        except Exception as e:self.failed.emit(str(e)+"\n\n"+traceback.format_exc())

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle(APP_NAME); self.resize(1120,760)
        self.paths={s:"" for s in ("NQ","ES","YM")}; self.report=None
        root=QWidget(); self.setCentralWidget(root); v=QVBoxLayout(root)
        h=QLabel("ChatGPT CATSE Desktop"); h.setStyleSheet("font-size:25px;font-weight:700;padding:8px")
        v.addWidget(h); v.addWidget(QLabel("Cross-Asset Temporal Signature Engine • Local NQ / ES / YM research"))
        box=QGroupBox("1. Select market CSV files"); row=QHBoxLayout(box); self.labels={}
        for s in self.paths:
            col=QVBoxLayout(); b=QPushButton(f"Choose {s} CSV"); b.clicked.connect(lambda _,sym=s:self.choose(sym))
            lab=QLabel("No file selected"); lab.setWordWrap(True); self.labels[s]=lab
            col.addWidget(b); col.addWidget(lab); row.addLayout(col)
        v.addWidget(box)
        opts=QGroupBox("2. Analysis settings"); r=QHBoxLayout(opts)
        r.addWidget(QLabel("Round-trip cost (bps)")); self.cost=QDoubleSpinBox(); self.cost.setRange(0,100); self.cost.setValue(1); r.addWidget(self.cost)
        r.addWidget(QLabel("Forward horizons (bars)")); self.hs=QComboBox(); self.hs.addItems(["5, 15, 30","5, 15","10, 20, 60"]); r.addWidget(self.hs)
        self.run=QPushButton("Run CATSE Analysis"); self.run.clicked.connect(self.start); r.addWidget(self.run)
        v.addWidget(opts); self.tabs=QTabWidget(); v.addWidget(self.tabs)
        self.results=QTextEdit(); self.results.setReadOnly(True); self.tabs.addTab(self.results,"Research Results")
        self.audit=QTableWidget(); self.audit.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.tabs.addTab(self.audit,"Data Quality")
        self.align=QTextEdit(); self.align.setReadOnly(True); self.tabs.addTab(self.align,"Timestamp Alignment")
        foot=QHBoxLayout(); exp=QPushButton("Export report (.txt)"); exp.clicked.connect(self.export); foot.addWidget(exp); foot.addStretch()
        foot.addWidget(QLabel("Local-only data processing • Exploratory research build")); v.addLayout(foot)
        self.setStyleSheet("""QMainWindow,QWidget{background:#111923;color:#dce6ef;font-size:13px}
        QGroupBox{border:1px solid #405367;border-radius:7px;margin-top:9px;padding:9px}
        QPushButton{background:#245b86;color:white;border:0;border-radius:5px;padding:10px}
        QPushButton:hover{background:#3479ad}
        QTextEdit,QTableWidget,QComboBox,QDoubleSpinBox{background:#1a2936;color:#e3edf6;border:1px solid #405367;padding:5px}
        QTabBar::tab{background:#1b2b39;padding:9px 16px} QTabBar::tab:selected{background:#2a4a64}""")
    def choose(self,s):
        p,_=QFileDialog.getOpenFileName(self,f"Select {s} CSV","","CSV files (*.csv)")
        if p:self.paths[s]=p; self.labels[s].setText(Path(p).name)
    def start(self):
        if any(not p for p in self.paths.values()):
            QMessageBox.warning(self,"Files required","Select all three files: NQ, ES and YM."); return
        horizons=[int(x.strip()) for x in self.hs.currentText().split(",")]
        self.run.setEnabled(False); self.results.setPlainText("Analysis running…")
        self.job=Job(self.paths.copy(),self.cost.value(),horizons)
        self.job.finished_ok.connect(self.show_result); self.job.failed.connect(self.show_error); self.job.start()
    def show_result(self,res):
        audits,lines,closes=res; self.report=(audits,lines,closes)
        self.results.setPlainText("\n".join(lines))
        self.audit.setRowCount(len(audits)); self.audit.setColumnCount(len(audits[0]))
        self.audit.setHorizontalHeaderLabels(list(audits[0]))
        for i,a in enumerate(audits):
            for j,k in enumerate(a):self.audit.setItem(i,j,QTableWidgetItem(str(a[k])))
        self.audit.resizeColumnsToContents()
        self.align.setPlainText(f"Exact common UTC timestamps: {len(closes):,}\nStart: {closes.index.min()}\nEnd: {closes.index.max()}\n\n{closes.head(10).to_string()}\n\nNo forward filling is performed.")
        self.run.setEnabled(True); self.tabs.setCurrentIndex(0)
    def show_error(self,msg):
        self.run.setEnabled(True); self.results.setPlainText("ANALYSIS ERROR\n\n"+msg); QMessageBox.critical(self,"CATSE error",msg.splitlines()[0])
    def export(self):
        if not self.report:QMessageBox.information(self,"No report","Run analysis first."); return
        p,_=QFileDialog.getSaveFileName(self,"Save report","CATSE_Report.txt","Text files (*.txt)")
        if p:
            audits,lines,closes=self.report
            with open(p,"w",encoding="utf-8") as f:
                f.write("\n".join(lines)+"\n\nDATA QUALITY\n"+pd.DataFrame(audits).to_string(index=False))
                f.write("\n\nALIGNED CLOSES\n"+closes.to_string())
            QMessageBox.information(self,"Saved",p)

if __name__=="__main__":
    app=QApplication(sys.argv); win=Window(); win.show(); sys.exit(app.exec())
