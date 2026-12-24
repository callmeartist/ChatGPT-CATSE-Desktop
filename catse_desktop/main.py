import sys,traceback
from pathlib import Path
import pandas as pd
from PySide6.QtCore import QThread,Signal
from PySide6.QtWidgets import *
from catse_desktop.engine import align_markets,descriptive_analysis,run_validation,HORIZONS
from catse_desktop.trader_desk import TraderDesk
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
APP_NAME="ChatGPT CATSE v3.0"
class AnalysisJob(QThread):
 done=Signal(object); failed=Signal(str)
 def __init__(self,paths,window,stride,folds,cost): super().__init__(); self.args=(paths,window,stride,folds,cost)
 def run(self):
  try:
   paths,window,stride,folds,cost=self.args; markets,closes,audits=align_markets(paths)
   corr,lead=descriptive_analysis(closes); results,preds,meta=run_validation(closes,window=window,stride=stride,folds=folds,cost_bps=cost)
   self.done.emit((closes,audits,corr,lead,results,preds,meta))
  except Exception as e:self.failed.emit(str(e)+"\n\n"+traceback.format_exc())
class Window(QMainWindow):
 def __init__(self):
  super().__init__(); self.setWindowTitle(APP_NAME); self.resize(1350,900); self.paths={s:"" for s in ("NQ","ES","YM")}; self.payload=None
  root=QWidget(); self.setCentralWidget(root); v=QVBoxLayout(root); h=QLabel(APP_NAME); h.setStyleSheet("font-size:27px;font-weight:700;padding:8px")
  v.addWidget(h); v.addWidget(QLabel("Cross-Asset Temporal Signature Engine • NQ / ES / YM • Local research workstation"))
  box=QGroupBox("1 | Historical market data"); grid=QGridLayout(box); self.labels={}
  for i,s in enumerate(self.paths):
   b=QPushButton("Select "+s+" CSV"); b.clicked.connect(lambda _,x=s:self.choose(x)); self.labels[s]=QLabel("No file selected"); self.labels[s].setWordWrap(True)
   grid.addWidget(b,0,i); grid.addWidget(self.labels[s],1,i)
  v.addWidget(box); settings=QGroupBox("2 | Research configuration"); row=QHBoxLayout(settings)
  row.addWidget(QLabel("Signature window")); self.window=QSpinBox(); self.window.setRange(5,250); self.window.setValue(20); row.addWidget(self.window)
  row.addWidget(QLabel("Stride")); self.stride=QSpinBox(); self.stride.setRange(1,20); self.stride.setValue(5); row.addWidget(self.stride)
  row.addWidget(QLabel("Walk-forward folds")); self.folds=QSpinBox(); self.folds.setRange(3,10); self.folds.setValue(5); row.addWidget(self.folds)
  row.addWidget(QLabel("Round-trip cost (bps)")); self.cost=QDoubleSpinBox(); self.cost.setRange(0,100); self.cost.setDecimals(2); self.cost.setValue(1); row.addWidget(self.cost)
  self.run=QPushButton("RUN COMPLETE CATSE v3.0"); self.run.clicked.connect(self.start); row.addWidget(self.run); v.addWidget(settings)
  self.status=QLabel("Ready • Select synchronized historical CSV files."); v.addWidget(self.status); self.tabs=QTabWidget(); v.addWidget(self.tabs)
  self.trader_desk=TraderDesk(); self.tabs.addTab(self.trader_desk,"Trader Desk")
  self.summary=self.texttab("Executive Summary"); self.audit=self.tabletab("Data Audit"); self.descriptive=self.texttab("Cross-Asset Structure")
  self.validation=self.tabletab("Walk-Forward Validation"); self.predictions=self.texttab("OOS Diagnostics"); self.charts=self.make_charts(); self.method=self.texttab("Methodology")
  foot=QHBoxLayout(); ex=QPushButton("Export Full Research Report (.txt)"); ex.clicked.connect(self.export); foot.addWidget(ex); foot.addStretch(); foot.addWidget(QLabel("Local processing • No market data uploaded")); v.addLayout(foot)
  self.setStyleSheet("""QMainWindow,QWidget{background:#101923;color:#dce7f0;font-size:13px} QGroupBox{border:1px solid #42596e;border-radius:7px;margin-top:9px;padding:9px}
  QPushButton{background:#245d88;color:white;border:0;border-radius:5px;padding:10px} QPushButton:hover{background:#347cae}
  QTextEdit,QTableWidget,QSpinBox,QDoubleSpinBox{background:#192a38;color:#e4edf5;border:1px solid #40586b;padding:5px}
  QTabBar::tab{background:#1b2d3c;padding:10px 16px} QTabBar::tab:selected{background:#2a506d}""")
 def make_charts(self):
  page=QWidget(); layout=QVBoxLayout(page); self.figure=Figure(figsize=(11,6)); self.canvas=FigureCanvasQTAgg(self.figure); layout.addWidget(self.canvas); self.tabs.addTab(page,"Charts"); return page
 def texttab(self,n):
  w=QTextEdit(); w.setReadOnly(True); self.tabs.addTab(w,n); return w
 def tabletab(self,n):
  w=QTableWidget(); w.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.tabs.addTab(w,n); return w
 def choose(self,s):
  p,_=QFileDialog.getOpenFileName(self,"Select "+s+" historical CSV","","CSV files (*.csv)")
  if p:self.paths[s]=p; self.labels[s].setText(Path(p).name)
 def start(self):
  if any(not p for p in self.paths.values()): QMessageBox.warning(self,"Missing data","Select one CSV each for NQ, ES and YM."); return
  self.run.setEnabled(False); self.status.setText("Running audit, signature extraction and purged walk-forward validation…")
  self.job=AnalysisJob(self.paths.copy(),self.window.value(),self.stride.value(),self.folds.value(),self.cost.value())
  self.job.done.connect(self.show_results); self.job.failed.connect(self.error); self.job.start()
 def fill_table(self,w,rows):
  w.setSortingEnabled(False)
  if not rows:w.setRowCount(0); w.setColumnCount(0); return
  keys=list(dict.fromkeys(k for r in rows for k in r)); w.setRowCount(len(rows)); w.setColumnCount(len(keys)); w.setHorizontalHeaderLabels(keys)
  for i,r in enumerate(rows):
   for j,k in enumerate(keys):
    val=r.get(k,""); val=f"{val:.6g}" if isinstance(val,float) else val; w.setItem(i,j,QTableWidgetItem(str(val)))
  w.resizeColumnsToContents(); w.setSortingEnabled(True)
 def show_results(self,p):
  self.payload=p; closes,audits,corr,lead,results,preds,meta=p; self.fill_table(self.audit,audits); self.fill_table(self.validation,results)
  usable=[x for x in results if x.get("Status")=="Exploratory OOS"]
  lines=["CHATGPT CATSE v3.0 — COMPLETE RESEARCH RUN","NOT A TRADING SIGNAL OR PROOF OF PROFITABILITY","",
   f"Exact aligned bars: {len(closes):,}",f"UTC range: {closes.index.min()} → {closes.index.max()}",
   f"Features: {meta['feature_count']} ({meta['signature_dimensions']} truncated signature coordinates)",
   f"Signature window: {meta['window']} bars | stride: {meta['stride']}","",
   "Return correlation matrix:",corr.round(4).to_string(),"","Exploratory lead/lag scan:",pd.DataFrame(lead).to_string(index=False),
   "","Walk-forward model rows completed: "+str(len(usable))]
  for h in HORIZONS:
   cand=[x for x in usable if x["Horizon"]==h and pd.notna(x.get("AUC"))]
   if cand:
    best=max(cand,key=lambda x:x["AUC"]); lines.append(f"{h} bars: {best['Model']} AUC={best['AUC']:.4f}; balanced accuracy={best['Balanced accuracy']:.4f}; FDR q={best.get('FDR q',float('nan')):.4f}")
  self.summary.setPlainText("\n".join(lines)); self.update_charts(corr,results); self.descriptive.setPlainText("RETURN CORRELATION\n"+corr.round(5).to_string()+"\n\nEXPLORATORY LEAD/LAG ±5 BARS\n"+pd.DataFrame(lead).to_string(index=False))
  diag=[]
  for (h,name),d in preds.items(): diag.append(f"{h}-bar | {name}: {len(d['y'])} OOS predictions; mean p={pd.Series(d['probability']).mean():.4f}; mean directional net proxy={pd.Series(d['net_proxy']).mean()*10000:.3f} bps")
  self.predictions.setPlainText("\n".join(diag) if diag else "No sufficient out-of-sample predictions.")
  self.method.setPlainText("""METHODS
• UTC normalization; exact common timestamps only; no forward-fill or interpolation.
• Predictors use trailing/present data only; target is future NQ close-to-close return.
• Three-dimensional piecewise-linear path signature through order 3: 3 first-, 9 second- and 27 third-order coordinates. Antisymmetric second-order terms are Lévy areas.
• Baselines: NQ-only lag/volatility; cross-asset return/correlation; CATSE signature-enhanced model.
• Regularized class-balanced logistic regression; scaling fitted within each training fold.
• Expanding chronological walk-forward folds; target-horizon purge before test.
• Metrics: AUC, balanced accuracy, Brier, log loss, directional return proxy, circular block bootstrap interval, circular-shift permutation diagnostic and Benjamini-Hochberg q-values.
• Directional net proxy subtracts assumed round-trip cost; it is not a fill-level simulator.

LIMITATIONS
• Research software, not financial advice or an automated trading system.
• Require multi-year, synchronized, contract-roll-aware data and separate RTH/ETH validation.
• Cost proxy omits spread dynamics, slippage, latency, partial fills and market impact.
• Circular-shift test is exploratory; statistical correction cannot eliminate data snooping.
• Do not deploy live based on one run or one market period.""")
  self.status.setText(f"Complete • {len(closes):,} aligned bars • {len(results)} model/horizon rows."); self.tabs.setCurrentWidget(self.summary); self.run.setEnabled(True)
 def update_charts(self,corr,results):
  self.figure.clear(); ax1=self.figure.add_subplot(1,2,1); ax2=self.figure.add_subplot(1,2,2)
  im=ax1.imshow(corr.to_numpy(),vmin=-1,vmax=1,cmap="coolwarm"); ax1.set_xticks(range(3),corr.columns); ax1.set_yticks(range(3),corr.index); ax1.set_title("Cross-asset return correlation"); self.figure.colorbar(im,ax=ax1,fraction=.046,pad=.04)
  valid=[r for r in results if "AUC" in r and pd.notna(r["AUC"])]
  models=list(dict.fromkeys(r["Model"] for r in valid)); horizons=sorted(set(r["Horizon"] for r in valid)); width=.8/max(1,len(models))
  for j,m in enumerate(models):
   vals=[]
   for h in horizons:
    item=next((r for r in valid if r["Model"]==m and r["Horizon"]==h),None); vals.append(item["AUC"] if item else float("nan"))
   ax2.bar([i-.4+width/2+j*width for i in range(len(horizons))],vals,width,label=m)
  ax2.axhline(.5,linestyle="--",linewidth=1); ax2.set_xticks(range(len(horizons)),[str(h) for h in horizons]); ax2.set_xlabel("Forecast horizon (bars)"); ax2.set_ylabel("Out-of-sample AUC"); ax2.set_ylim(0,1); ax2.set_title("Walk-forward model comparison")
  if models: ax2.legend(fontsize=8)
  self.figure.tight_layout(); self.canvas.draw()
 def error(self,msg):
  self.run.setEnabled(True); self.status.setText("Run failed."); self.summary.setPlainText(msg); QMessageBox.critical(self,"CATSE error",msg.splitlines()[0])
 def export(self):
  if not self.payload: QMessageBox.information(self,"No report","Run the complete analysis first."); return
  path,_=QFileDialog.getSaveFileName(self,"Export CATSE report","CATSE_v3_Report.txt","Text files (*.txt)")
  if not path:return
  closes,audits,corr,lead,results,preds,meta=self.payload
  with open(path,"w",encoding="utf-8") as f:
   f.write(self.summary.toPlainText()+"\n\nDATA AUDIT\n"+pd.DataFrame(audits).to_string(index=False))
   f.write("\n\nWALK-FORWARD VALIDATION\n"+pd.DataFrame(results).to_string(index=False))
   f.write("\n\nCROSS-ASSET STRUCTURE\n"+corr.to_string()+"\n"+pd.DataFrame(lead).to_string(index=False))
   f.write("\n\nMETHODOLOGY\n"+self.method.toPlainText()+"\n\nALIGNED CLOSES\n"+closes.to_string())
  QMessageBox.information(self,"Report exported",path)
if __name__=="__main__":
 app=QApplication(sys.argv); w=Window(); w.show(); sys.exit(app.exec())
