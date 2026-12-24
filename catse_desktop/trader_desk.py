"""Practical day-trading risk desk and local trade journal for CATSE."""
from __future__ import annotations
import math, os, sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGroupBox,QLabel,QComboBox,QDoubleSpinBox,QSpinBox,QLineEdit,QTextEdit,QPushButton,QTableWidget,QTableWidgetItem,QMessageBox,QHeaderView)

ET=ZoneInfo("America/New_York")
CONTRACTS={
 "NQ":("E-mini Nasdaq-100",0.25,5.00),
 "MNQ":("Micro E-mini Nasdaq-100",0.25,0.50),
 "ES":("E-mini S&P 500",0.25,12.50),
 "MES":("Micro E-mini S&P 500",0.25,1.25),
 "YM":("E-mini Dow",1.00,5.00),
 "MYM":("Micro E-mini Dow",1.00,0.50),
}

def calculate_position(equity,risk_pct,entry,stop,target,tick_size,tick_value,round_trip_cost=0.0,max_contracts=10,minimum_rr=3.0,side="Long"):
    """Transparent futures sizing; cost input should include estimated round-trip fees/slippage."""
    vals=(equity,risk_pct,entry,stop,target,tick_size,tick_value,round_trip_cost)
    if not all(math.isfinite(float(x)) for x in vals): raise ValueError("All calculator values must be finite numbers.")
    if equity<=0 or risk_pct<=0 or risk_pct>100: raise ValueError("Equity must be positive and risk percentage between 0 and 100.")
    if tick_size<=0 or tick_value<=0 or round_trip_cost<0 or max_contracts<1: raise ValueError("Tick values and contract limit must be positive; costs cannot be negative.")
    if min(entry,stop,target)<=0: raise ValueError("Entry, stop and target must be positive prices.")
    geometry_ok=(stop<entry<target) if side=="Long" else (target<entry<stop)
    stop_distance=abs(entry-stop); target_distance=abs(target-entry)
    price_rr=target_distance/stop_distance if stop_distance else 0.0
    budget=equity*risk_pct/100.0
    risk_contract=(stop_distance/tick_size)*tick_value+round_trip_cost
    raw=math.floor(budget/risk_contract) if risk_contract>0 else 0
    qty=min(raw,int(max_contracts))
    actual=qty*risk_contract
    reward_contract=(target_distance/tick_size)*tick_value-round_trip_cost
    rr=reward_contract/risk_contract if risk_contract>0 else 0.0
    reasons=[]
    if not geometry_ok: reasons.append("Entry, stop and target are not correctly ordered for this side.")
    if rr<minimum_rr: reasons.append(f"Reward/risk is below the {minimum_rr:.2f}:1 minimum.")
    if qty<1: reasons.append("Risk budget is too small for one contract at this stop distance.")
    if raw>max_contracts: reasons.append(f"Contract count capped at {max_contracts}.")
    return {"risk_budget":budget,"stop_distance":stop_distance,"risk_per_contract":risk_contract,"contracts":qty,"actual_risk":actual,"reward_risk":rr,"price_reward_risk":price_rr,"estimated_gross_reward":qty*reward_contract,"geometry_ok":geometry_ok,"allowed_by_calculator":geometry_ok and rr>=minimum_rr and qty>=1,"reasons":reasons}

def database_path():
    folder=Path(os.environ.get("APPDATA",Path.home()))/"ChatGPTCATSE"
    folder.mkdir(parents=True,exist_ok=True)
    return folder/"trading_journal.sqlite3"

class TradeStore:
    def __init__(self,path=None):
        self.path=path or database_path()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as con:
            con.execute("""CREATE TABLE IF NOT EXISTS trades(
            id INTEGER PRIMARY KEY AUTOINCREMENT,created_utc TEXT NOT NULL,session_date TEXT NOT NULL,
            symbol TEXT NOT NULL,side TEXT NOT NULL,entry REAL NOT NULL,stop REAL NOT NULL,target REAL NOT NULL,
            contracts INTEGER NOT NULL,planned_risk REAL NOT NULL,reward_risk REAL NOT NULL,
            setup TEXT NOT NULL DEFAULT '',notes TEXT NOT NULL DEFAULT '',realized_pnl REAL)""")
            con.execute("CREATE INDEX IF NOT EXISTS idx_trades_session ON trades(session_date,id)")
    def connect(self): return sqlite3.connect(str(self.path))
    @staticmethod
    def session_date(): return datetime.now(ET).date().isoformat()
    def add(self,symbol,side,entry,stop,target,contracts,planned_risk,rr,setup,notes):
        now=datetime.now(ET)
        with self.connect() as con:
            cur=con.execute("""INSERT INTO trades(created_utc,session_date,symbol,side,entry,stop,target,contracts,planned_risk,reward_risk,setup,notes)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(datetime.utcnow().isoformat(timespec="seconds")+"Z",now.date().isoformat(),symbol,side,entry,stop,target,contracts,planned_risk,rr,setup,notes))
            return cur.lastrowid
    def set_result(self,trade_id,pnl):
        with self.connect() as con: con.execute("UPDATE trades SET realized_pnl=? WHERE id=?",(float(pnl),int(trade_id)))
    def daily_stats(self,max_consecutive_losses):
        day=self.session_date()
        with self.connect() as con:
            rows=con.execute("SELECT realized_pnl FROM trades WHERE session_date=? ORDER BY id DESC",(day,)).fetchall()
        recent=[r[0] for r in rows if r[0] is not None]
        pnl=float(sum(recent)); streak=0
        for result in recent:
            if result<0: streak+=1
            else: break
        return {"date":day,"pnl":pnl,"completed":len(recent),"loss_streak":streak,"streak_limit_hit":streak>=max_consecutive_losses}
    def recent(self,limit=100):
        with self.connect() as con:
            return con.execute("""SELECT id,session_date,symbol,side,entry,stop,target,contracts,planned_risk,reward_risk,setup,realized_pnl
            FROM trades ORDER BY id DESC LIMIT ?""",(int(limit),)).fetchall()

class TraderDesk(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent); self.store=TradeStore(); self.selected_trade_id=None; self.last_calculation=None
        root=QVBoxLayout(self)
        intro=QLabel("Execution discipline • Futures position sizing • Daily loss guard • Local journal\nNo live feed or automatic orders. Verify contract specifications and broker costs.")
        intro.setWordWrap(True); root.addWidget(intro)
        top=QHBoxLayout()
        plan=QGroupBox("1 | Pre-trade risk calculator"); form=QFormLayout(plan)
        self.symbol=QComboBox(); self.symbol.addItems(CONTRACTS.keys())
        self.side=QComboBox(); self.side.addItems(["Long","Short"])
        self.equity=self.money(10000,1,100000000); self.risk_pct=self.number(0.5,0.01,10,2,0.01)
        self.entry=self.number(20000,0.0001,10000000,4); self.stop=self.number(19950,0.0001,10000000,4); self.target=self.number(20150,0.0001,10000000,4)
        self.tick_size=self.number(0.25,0.000001,100000,6); self.tick_value=self.money(5,0.0001,1000000); self.cost=self.money(0,0,1000000)
        self.max_contracts=QSpinBox(); self.max_contracts.setRange(1,1000); self.max_contracts.setValue(10)
        self.min_rr=self.number(3,1,20,2,0.25)
        for label,w in [("Instrument",self.symbol),("Side",self.side),("Account equity ($)",self.equity),("Risk per trade (%)",self.risk_pct),("Entry",self.entry),("Stop",self.stop),("Target",self.target),("Tick size",self.tick_size),("Tick value ($ / tick)",self.tick_value),("Round-trip cost ($ / contract)",self.cost),("Maximum contracts",self.max_contracts),("Minimum R:R",self.min_rr)]: form.addRow(label,w)
        self.symbol.currentTextChanged.connect(self.set_contract_defaults)
        self.calculate_button=QPushButton("Calculate trade"); self.calculate_button.clicked.connect(self.calculate); form.addRow(self.calculate_button)
        top.addWidget(plan,2)
        rules=QGroupBox("2 | Daily risk guard"); rf=QFormLayout(rules)
        self.daily_limit_pct=self.number(1.5,0.1,20,2,0.1); self.loss_streak_limit=QSpinBox(); self.loss_streak_limit.setRange(1,20); self.loss_streak_limit.setValue(3)
        self.daily_pnl_label=QLabel("$0.00"); self.loss_streak_label=QLabel("0")
        self.guard_label=QLabel("Calculate a trade to check the guard."); self.guard_label.setWordWrap(True)
        rf.addRow("Daily loss limit (% of equity)",self.daily_limit_pct); rf.addRow("Consecutive-loss limit",self.loss_streak_limit)
        rf.addRow("Today's realised P&L (ET)",self.daily_pnl_label); rf.addRow("Current loss streak",self.loss_streak_label); rf.addRow("Guard status",self.guard_label)
        self.result_label=QLabel("Enter a trade plan, then calculate."); self.result_label.setWordWrap(True); self.result_label.setStyleSheet("font-size:15px;font-weight:600;padding:8px"); rf.addRow(self.result_label)
        self.save_button=QPushButton("Save allowed trade to journal"); self.save_button.setEnabled(False); self.save_button.clicked.connect(self.save_trade); rf.addRow(self.save_button)
        top.addWidget(rules,3); root.addLayout(top)
        jb=QGroupBox("3 | Local trade journal"); jl=QVBoxLayout(jb); ef=QFormLayout()
        self.setup=QLineEdit(); self.setup.setPlaceholderText("e.g. HTF bias + liquidity sweep + 1m CISD")
        self.notes=QTextEdit(); self.notes.setPlaceholderText("Plan quality, execution notes, mistakes, optional screenshot path…"); self.notes.setMaximumHeight(60)
        ef.addRow("Setup tag",self.setup); ef.addRow("Notes",self.notes); jl.addLayout(ef)
        controls=QHBoxLayout(); self.realized=self.number(0,-10000000,10000000,2,1)
        self.update_result_button=QPushButton("Update selected trade P&L ($)"); self.update_result_button.clicked.connect(self.update_result)
        self.refresh_button=QPushButton("Refresh journal"); self.refresh_button.clicked.connect(self.refresh)
        controls.addWidget(QLabel("Realised result ($):")); controls.addWidget(self.realized); controls.addWidget(self.update_result_button); controls.addWidget(self.refresh_button); controls.addStretch(); jl.addLayout(controls)
        self.table=QTableWidget(); self.table.setColumnCount(12)
        self.table.setHorizontalHeaderLabels(["ID","ET date","Symbol","Side","Entry","Stop","Target","Qty","Planned risk $","R:R","Setup","Realised P&L $"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows); self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.table.itemSelectionChanged.connect(self.select_trade)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents); self.table.horizontalHeader().setStretchLastSection(True)
        jl.addWidget(self.table); root.addWidget(jb,1)
        self.set_contract_defaults(self.symbol.currentText()); self.refresh()
    @staticmethod
    def number(value,minimum,maximum,decimals=2,step=0.1):
        w=QDoubleSpinBox(); w.setRange(minimum,maximum); w.setDecimals(decimals); w.setSingleStep(step); w.setValue(value); return w
    @staticmethod
    def money(value,minimum,maximum): return TraderDesk.number(value,minimum,maximum,2,10)
    def set_contract_defaults(self,symbol):
        _,ts,tv=CONTRACTS[symbol]; self.tick_size.setValue(ts); self.tick_value.setValue(tv)
    def calculate(self):
        try:
            r=calculate_position(self.equity.value(),self.risk_pct.value(),self.entry.value(),self.stop.value(),self.target.value(),self.tick_size.value(),self.tick_value.value(),self.cost.value(),self.max_contracts.value(),self.min_rr.value(),self.side.currentText())
            stats=self.store.daily_stats(self.loss_streak_limit.value()); daily_limit=self.equity.value()*self.daily_limit_pct.value()/100
            daily_locked=stats["pnl"]<=-daily_limit; streak_locked=stats["streak_limit_hit"]; guard_ok=not daily_locked and not streak_locked
            allowed=r["allowed_by_calculator"] and guard_ok; self.last_calculation=r
            lines=[f"Risk budget: {'$'}{r['risk_budget']:,.2f}",f"Risk per contract: {'$'}{r['risk_per_contract']:,.2f}",f"Suggested quantity: {r['contracts']} contract(s)",f"Planned total risk: {'$'}{r['actual_risk']:,.2f}",f"Reward / risk: {r['reward_risk']:.2f}:1",f"Estimated reward at target: {'$'}{r['estimated_gross_reward']:,.2f}"]
            reasons=list(r["reasons"])
            if daily_locked: reasons.append("Daily realised-loss limit reached: no new trade.")
            if streak_locked: reasons.append("Consecutive-loss limit reached: stop trading for this session.")
            if r["contracts"]==self.max_contracts.value(): lines.append("Note: quantity may be capped by your maximum-contract setting.")
            lines.append("STATUS: "+("TRADE PASSES CONFIGURED CHECKS" if allowed else "DO NOT TAKE — CHECKS FAILED"))
            if reasons: lines.extend([""]+["• "+x for x in reasons])
            self.result_label.setText("\n".join(lines))
            self.guard_label.setText(f"{'LOCKED' if not guard_ok else 'CLEAR'} | Daily loss limit: {'$'}{daily_limit:,.2f} | ET session: {stats['date']}")
            self.guard_label.setStyleSheet("color:#ff8585;font-weight:700" if not guard_ok else "color:#8de0aa")
            self.save_button.setEnabled(allowed)
        except Exception as exc:
            self.last_calculation=None; self.save_button.setEnabled(False); self.result_label.setText("Cannot calculate: "+str(exc))
    def save_trade(self):
        # Recalculate from the current field values; never save a stale plan.
        self.calculate()
        if not self.last_calculation or not self.last_calculation["allowed_by_calculator"] or not self.save_button.isEnabled(): return
        stats=self.store.daily_stats(self.loss_streak_limit.value()); daily_limit=self.equity.value()*self.daily_limit_pct.value()/100
        if stats["pnl"]<=-daily_limit or stats["streak_limit_hit"]:
            QMessageBox.warning(self,"Daily guard active","The daily risk guard is active. No new trade was saved."); self.calculate(); return
        r=self.last_calculation
        tid=self.store.add(self.symbol.currentText(),self.side.currentText(),self.entry.value(),self.stop.value(),self.target.value(),r["contracts"],r["actual_risk"],r["reward_risk"],self.setup.text().strip(),self.notes.toPlainText().strip())
        self.setup.clear(); self.notes.clear(); self.last_calculation=None; self.save_button.setEnabled(False)
        self.refresh(); self.guard_label.setText(f"Trade #{tid} saved locally. Add realised P&L after closing, then calculate the next plan.")
    def select_trade(self):
        rows=self.table.selectionModel().selectedRows()
        self.selected_trade_id=int(self.table.item(rows[0].row(),0).text()) if rows else None
    def update_result(self):
        if self.selected_trade_id is None:
            QMessageBox.information(self,"Select a trade","Select a journal row first."); return
        self.store.set_result(self.selected_trade_id,self.realized.value()); self.refresh(); self.calculate()
    def refresh(self):
        rows=self.store.recent(100); self.table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,value in enumerate(row):
                display="Open / not entered" if value is None else (f"{value:.2f}" if isinstance(value,float) else str(value))
                self.table.setItem(i,j,QTableWidgetItem(display))
        self.table.resizeRowsToContents(); stats=self.store.daily_stats(self.loss_streak_limit.value())
        self.daily_pnl_label.setText(f"{'$'}{stats['pnl']:,.2f}"); self.loss_streak_label.setText(str(stats["loss_streak"]))
        if self.last_calculation: self.calculate()
