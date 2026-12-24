from catse_desktop.trader_desk import calculate_position, TradeStore

def test_position_size_and_risk_budget():
    r=calculate_position(10000,0.5,20000,19999.5,20001.5,0.25,5,0,10,3,"Long")
    assert r["contracts"]==5
    assert r["risk_budget"]==50
    assert r["actual_risk"]==50
    assert r["allowed_by_calculator"] is True

def test_rejects_less_than_three_to_one():
    r=calculate_position(10000,0.5,20000,19999.5,20000.5,0.25,5,side="Long")
    assert r["reward_risk"]==1
    assert r["allowed_by_calculator"] is False

def test_rejects_wrong_trade_geometry():
    r=calculate_position(10000,0.5,20000,20010,20030,0.25,5,side="Long")
    assert r["geometry_ok"] is False
    assert r["allowed_by_calculator"] is False

def test_journal_persists_and_updates_result(tmp_path):
    store=TradeStore(tmp_path/"journal.sqlite3")
    tid=store.add("MNQ","Long",20000,19990,20030,1,20,3,"sweep","test")
    store.set_result(tid,42.5)
    row=store.recent(1)[0]
    assert row[0]==tid and row[2]=="MNQ" and row[-1]==42.5

def test_round_trip_costs_reduce_net_reward_risk():
    r=calculate_position(10000,0.5,100,99,103,1,10,2,10,3,"Long")
    assert r["price_reward_risk"]==3
    assert round(r["reward_risk"],6)==round(28/12,6)
    assert r["allowed_by_calculator"] is False
