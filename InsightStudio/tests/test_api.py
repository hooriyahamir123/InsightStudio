"""Smoke + correctness tests. Run:  python -m pytest -q   (or)   python tests/test_api.py"""
import sys, time, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.server import app, STATE
import numpy as np


def get(c, url):
    r = c.get(url)
    return r.status_code, r.get_json() if r.is_json else r.data


def wait_ready(c, ds="superstore", t=60):
    t0 = time.time()
    while STATE[ds]["status"] == "loading" and time.time() - t0 < t:
        time.sleep(0.3)


def test_all():
    c = app.test_client()
    wait_ready(c)
    code, d = get(c, "/api/datasets"); assert code == 200 and d[0]["status"] == "ready"
    code, m = get(c, "/api/meta"); assert m["rows"] == 9993 and len(m["months"]) == 48
    code, o = get(c, "/api/overview"); assert code == 200 and abs(o["kpis"]["sales"] - 2296919.36) < 5, o["kpis"]["sales"]
    code, o2 = get(c, "/api/overview?category=Furniture&region=West"); assert code == 200 and o2["kpis"]["sales"] < o["kpis"]["sales"]
    # truth meter: exact decomposition for every window/basis
    for w in (1, 3, 6, 12):
        for b in ("prev", "yoy"):
            code, t = get(c, f"/api/truth?window={w}&basis={b}&end=2017-12")
            assert code == 200 and "error" not in t, (w, b, t)
            assert abs(t["reported"] - (t["oneoff"] + t["seasonal"] + t["genuine"])) < 1e-9
            assert abs(np.mean(t["seasonal_index"]) - 1) < 1e-9
    code, t = get(c, "/api/truth?window=12&basis=prev&end=2014-06"); assert code == 200 and "error" in t
    assert get(c, "/api/truth?window=5")[0] == 400
    assert get(c, "/api/truth?basis=zzz")[0] == 400
    assert get(c, "/api/truth?end=1999-01")[0] == 400
    assert get(c, "/api/overview?category=Nope")[0] == 400
    for by in ("category", "sub_category", "region", "segment", "state"):
        code, p = get(c, f"/api/profit?by={by}"); assert code == 200 and p["rows"]
    assert get(c, "/api/profit?by=hack")[0] == 400
    code, dsc = get(c, "/api/discount?cap=0.3"); assert code == 200 and dsc["levels"]
    assert get(c, "/api/discount?cap=9")[0] == 400 and get(c, "/api/discount?cap=abc")[0] == 400
    for t_ in ["Total", "Category: Furniture", "Region: West"]:
        code, f = get(c, f"/api/forecast?target={t_.replace(' ', '%20')}"); assert code == 200 and len(f["future"]["values"]) == 6
        assert len(f["test"]["actual"]) == 12 and f["n_train"] == 36
        assert all(v >= 0 for v in f["future"]["values"])
    assert get(c, "/api/forecast?target=Bogus")[0] == 400
    assert len(get(c, "/api/forecast_summary")[1]) == 8
    for k in ("customers", "products"):
        code, s = get(c, f"/api/segments?kind={k}"); assert code == 200 and s["k"] >= 3 and sum(x["n"] for x in s["clusters"]) == s["n"]
    assert get(c, "/api/segments?kind=x")[0] == 400
    code, a = get(c, "/api/anomalies"); assert code == 200 and a["n_flagged"] > 0
    assert get(c, "/api/anomalies?contamination=0.9")[0] == 400
    code, ac = get(c, "/api/actions"); assert code == 200 and len(ac) >= 5 and all(r["evidence"] for r in ac)
    code, q = get(c, "/api/quality"); assert q["rows_clean"] == 9993 and q["rows_raw"] == 9994
    code, l = get(c, "/api/lab"); assert code == 200 and l["forecast"]["rolling"]
    for n in ("model_comparison", "anomalies", "cleaning_log"):
        code, b = get(c, f"/api/export/{n}.csv"); assert code == 200 and len(b) > 50
    assert get(c, "/api/export/zzz.csv")[0] == 404
    assert get(c, "/api/meta?ds=nope")[0] == 404
    for by in ("product", "customer", "state", "city"):
        code, lb = get(c, f"/api/leaderboard?by={by}&metric=profit"); assert code == 200 and len(lb["top"]) == 10
    assert get(c, "/api/leaderboard?by=hack")[0] == 400
    code, od = get(c, "/api/orders?year=2017&loss=1"); assert code == 200 and od["total"] > 0 and od["profit"] < 0
    assert get(c, "/api/orders?q=zzzzzz")[1]["total"] == 0
    assert get(c, "/api/export/orders.csv?q=Avery")[0] == 200
    code, w = get(c, "/api/whatif?cap=0.8"); assert abs(w["profit_after"] - w["profit_before"]) < 1e-6 and w["lines_affected"] == 0
    assert get(c, "/api/whatif?retention=2")[0] == 400
    cid = get(c, "/api/customers")[1][0]["customer_id"]
    code, cp = get(c, f"/api/customer?id={cid}"); assert code == 200 and cp["orders"] > 0
    assert get(c, "/api/customer?id=NOPE")[0] == 404
    code, cm = get(c, "/api/compare?y1=2016&y2=2017"); assert code == 200 and abs(cm["k2"]["sales"] - sum(r["sales2"] for r in cm["category"])) < 1e-6
    # upload validation
    bad = c.post("/api/upload/superstore", data={"file": (io.BytesIO(b"a,b\n1,2\n"), "x.csv")}, content_type="multipart/form-data")
    assert bad.status_code == 400 and "Missing columns" in bad.get_json()["error"]
    bad = c.post("/api/upload/superstore", data={"file": (io.BytesIO(b"x"), "x.exe")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    assert c.post("/api/upload/superstore").status_code == 400
    assert STATE["superstore"]["status"] == "ready"
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    test_all()
