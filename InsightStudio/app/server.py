"""Flask backend for Insight Studio. Serves the JSON API and the static single-page frontend."""
from __future__ import annotations
import io
import sys
import threading
import traceback
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, Response

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import config, engine, retail2, quality, explore           # noqa: E402
from src.util import jsonable                                        # noqa: E402

app = Flask(__name__, static_folder=str(Path(__file__).parent / "static"), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 150 * 1024 * 1024
app.json.sort_keys = False

STATE = {
    "superstore": dict(id="superstore", name="Sample Superstore", status="idle", error=None, obj=None, source="", custom=False),
    "retail2": dict(id="retail2", name="Online Retail II", status="missing", error=None, obj=None, source="", custom=False),
}
LOCK = threading.Lock()

BY_OPTIONS = {"category", "sub_category", "region", "segment", "state", "ship_mode"}
KINDS = {"customers", "products"}


# ---------------------------------------------------------------- loading
def _find(ds: str):
    up = list(config.UPLOADS.glob(f"{ds}.*"))
    if up:
        return up[0], True
    if ds == "superstore":
        p = config.RAW / config.SS_FILE
        return (p, False) if p.exists() else (None, False)
    for n in config.R2_NAMES:
        p = config.RAW / n
        if p.exists():
            return p, False
    return None, False


def _warm(obj):
    """Pre-compute the slow sections in the background so the UI feels instant."""
    def run():
        try:
            for fn in (obj.forecast_summary, lambda: obj.segments("customers"), obj.anomalies, obj.actions, obj.lab,
                       lambda: obj.segments("products")):
                try:
                    fn()
                except Exception:           # products / lab are not available for every dataset
                    pass
        except Exception:
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()


def load_dataset(ds: str, background=True):
    path, custom = _find(ds)
    st = STATE[ds]
    if path is None:
        st.update(status="missing", obj=None, error=None, custom=False)
        return

    def run():
        try:
            st.update(status="loading", error=None, source=str(path), custom=custom)
            obj = engine.Superstore(path) if ds == "superstore" else retail2.OnlineRetail(path)
            st.update(status="ready", obj=obj, error=None)
            _warm(obj)
        except Exception as e:                                            # noqa: BLE001
            traceback.print_exc()
            st.update(status="error", obj=None, error=str(e))

    if background:
        st.update(status="loading")
        threading.Thread(target=run, daemon=True).start()
    else:
        run()


def get_obj(ds: str):
    if ds not in STATE:
        raise ApiError(f"Unknown dataset '{ds}'", 404)
    st = STATE[ds]
    if st["status"] == "ready":
        return st["obj"]
    if st["status"] == "loading":
        raise ApiError(f"{st['name']} is still loading - please wait a moment", 503)
    if st["status"] == "error":
        raise ApiError(f"{st['name']} could not be loaded: {st['error']}", 500)
    raise ApiError(f"{st['name']} file not found. Upload it in the Data page.", 404)


# ---------------------------------------------------------------- errors
class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.msg, self.code = msg, code


@app.errorhandler(ApiError)
def handle_api(e):
    return jsonify(error=e.msg), e.code


@app.errorhandler(413)
def too_big(_):
    return jsonify(error="File is too large (limit 150 MB)"), 413


@app.errorhandler(Exception)
def handle_any(e):
    if hasattr(e, "code") and isinstance(e.code, int) and e.code < 500:
        return jsonify(error=getattr(e, "description", str(e))), e.code
    traceback.print_exc()
    return jsonify(error=f"Server error: {e}"), 500


def ok(payload):
    return jsonify(jsonable(payload))


def dsarg():
    return request.args.get("ds", "superstore")


def filters():
    return dict(category=request.args.get("category") or None, region=request.args.get("region") or None,
                segment=request.args.get("segment") or None)


def check_filters(obj, f):
    opts = obj.options() if hasattr(obj, "options") and obj.kind == "retail" else {}
    for k, v in f.items():
        if v and v != "All" and v not in opts.get(k, []):
            raise ApiError(f"Unknown {k}: {v}")


def num(name, default, lo, hi, cast=float):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    try:
        v = cast(raw)
    except ValueError:
        raise ApiError(f"Parameter '{name}' must be a number")
    if not (lo <= v <= hi):
        raise ApiError(f"Parameter '{name}' must be between {lo} and {hi}")
    return v


# ---------------------------------------------------------------- routes
@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/datasets")
def datasets():
    out = []
    for ds, st in STATE.items():
        out.append(dict(id=ds, name=st["name"], status=st["status"], error=st["error"], custom=st["custom"],
                        expected=("Sample - Superstore.csv" if ds == "superstore" else "online_retail_II.xlsx (UCI, both sheets)")))
    return ok(out)


@app.get("/api/meta")
def meta():
    return ok(get_obj(dsarg()).meta())


@app.get("/api/overview")
def overview():
    o, f = get_obj(dsarg()), filters()
    check_filters(o, f)
    return ok(o.overview(**f))


@app.get("/api/truth")
def truth():
    o, f = get_obj(dsarg()), filters()
    check_filters(o, f)
    window = num("window", 3, 1, 12, int)
    if window not in (1, 3, 6, 12):
        raise ApiError("window must be 1, 3, 6 or 12")
    basis = request.args.get("basis", "prev")
    if basis not in ("prev", "yoy"):
        raise ApiError("basis must be 'prev' or 'yoy'")
    end = request.args.get("end") or None
    if end and end not in o.meta()["months"]:
        raise ApiError("end must be one of the available months (YYYY-MM)")
    res = o.truth(end=end, window=window, basis=basis, **f)
    return ok(res)


@app.get("/api/profit")
def profit():
    o, f = get_obj(dsarg()), filters()
    if not o.caps.get("profit"):
        raise ApiError("This dataset has no profit data", 400)
    check_filters(o, f)
    by = request.args.get("by", "sub_category")
    if by not in BY_OPTIONS:
        raise ApiError(f"'by' must be one of {sorted(BY_OPTIONS)}")
    return ok(o.profit(by=by, **f))


@app.get("/api/discount")
def discount():
    o, f = get_obj(dsarg()), filters()
    if not o.caps.get("discount"):
        raise ApiError("This dataset has no discount data", 400)
    check_filters(o, f)
    return ok(o.discount(cap=num("cap", 0.30, 0.0, 0.8), **f))


@app.get("/api/forecast")
def forecast():
    o = get_obj(dsarg())
    target = request.args.get("target") or o.meta()["targets"][0]
    if target not in o.meta()["targets"]:
        raise ApiError("Unknown forecast target")
    return ok(o.forecast(target))


@app.get("/api/forecast_summary")
def forecast_summary():
    return ok(get_obj(dsarg()).forecast_summary())


@app.get("/api/segments")
def segments():
    o = get_obj(dsarg())
    kind = request.args.get("kind", "customers")
    if kind not in KINDS:
        raise ApiError("kind must be 'customers' or 'products'")
    if o.kind != "retail" and kind == "products":
        raise ApiError("Product segmentation needs profit and discount columns", 400)
    return ok(o.segments(kind))


@app.get("/api/anomalies")
def anomalies():
    o = get_obj(dsarg())
    return ok(o.anomalies(num("contamination", 0.02 if o.kind == "retail" else 0.01, 0.005, 0.10)))


@app.get("/api/actions")
def actions():
    return ok(get_obj(dsarg()).actions())


@app.get("/api/quality")
def quality_report():
    return ok(get_obj(dsarg()).quality())


@app.get("/api/lab")
def lab():
    o = get_obj(dsarg())
    if not o.caps.get("lab"):
        raise ApiError("The robustness lab is available for Sample Superstore only", 400)
    return ok(o.lab())


def retail_obj():
    o = get_obj(dsarg())
    if o.kind != "retail":
        raise ApiError("This page is available for Sample Superstore only", 400)
    return o


def order_args():
    year = num("year", 0, 0, 2100, int)
    return dict(q=request.args.get("q", "")[:80], year=year or None, loss_only=request.args.get("loss") == "1")


@app.get("/api/leaderboard")
def leaderboard():
    o = retail_obj()
    by = request.args.get("by", "product")
    metric = request.args.get("metric", "sales")
    if by not in explore.LEADER_KEYS or metric not in ("sales", "profit", "units"):
        raise ApiError("Unknown leaderboard option")
    return ok(explore.leaderboard(o.df, by, metric))


@app.get("/api/orders")
def orders():
    d = explore.filter_orders(retail_obj().df, **order_args())
    return ok(dict(total=int(len(d)), sales=float(d["sales"].sum()), profit=float(d["profit"].sum()),
                   rows=d.head(200).to_dict("records")))


@app.get("/api/customers")
def customers():
    return ok(explore.customer_search(retail_obj().df, request.args.get("q", "")[:40]))


@app.get("/api/customer")
def customer():
    p = explore.customer_profile(retail_obj().df, request.args.get("id", ""))
    if p is None:
        raise ApiError("Customer not found", 404)
    return ok(p)


@app.get("/api/compare")
def compare():
    o = retail_obj()
    ys = sorted(int(y) for y in o.df["order_date"].dt.year.unique())
    y1, y2 = num("y1", ys[-2], ys[0], ys[-1], int), num("y2", ys[-1], ys[0], ys[-1], int)
    return ok(explore.year_compare(o.df, y1, y2))


@app.get("/api/whatif")
def whatif():
    o = retail_obj()
    return ok(explore.what_if(o.df, num("cap", 0.2, 0.0, 0.8), num("retention", 0.7, 0.0, 1.0)))


@app.get("/api/export/<name>.csv")
def export(name):
    import pandas as pd
    o = get_obj(dsarg())
    if name == "orders":
        df = explore.filter_orders(retail_obj().df, **order_args())
    elif name == "model_comparison":
        rows = []
        for t in o.meta()["targets"]:
            for m in o.forecast(t)["metrics"]:
                rows.append(dict(target=t, model=m["model"], mae=round(m["mae"], 2), rmse=round(m["rmse"], 2),
                                 improvement_vs_seasonal_naive=round(m["vs_baseline"], 4)))
        df = pd.DataFrame(rows)
    elif name == "anomalies":
        df = pd.DataFrame(jsonable(o.anomalies()["lines"])).drop(columns=["causes"], errors="ignore")
    elif name == "cleaning_log":
        df = pd.DataFrame(o.quality()["cleaning_log"])
    else:
        raise ApiError("Unknown export", 404)
    return Response(df.to_csv(index=False), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}.csv"})


@app.post("/api/upload/<ds>")
def upload(ds):
    if ds not in STATE:
        raise ApiError("Unknown dataset", 404)
    f = request.files.get("file")
    if f is None or not f.filename:
        raise ApiError("No file received")
    ext = Path(f.filename).suffix.lower()
    allowed = {".csv"} if ds == "superstore" else {".csv", ".xlsx"}
    if ext not in allowed:
        raise ApiError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed))}")
    data = f.read()
    config.UPLOADS.mkdir(parents=True, exist_ok=True)
    if ds == "superstore":
        try:
            raw = quality.read_csv_any(io.BytesIO(data))
        except Exception as e:                                                       # noqa: BLE001
            raise ApiError(f"Could not read the CSV: {e}")
        errs = quality.validate_schema(raw)
        if errs:
            raise ApiError("Validation failed - " + "; ".join(errs))
    else:
        try:
            frames = retail2.read_any(io.BytesIO(data), ext) if ext == ".xlsx" else [quality.read_csv_any(io.BytesIO(data))]
        except Exception as e:                                                       # noqa: BLE001
            raise ApiError(f"Could not read the file: {e}")
        errs = retail2.validate(frames)
        if errs:
            raise ApiError("Validation failed - " + "; ".join(errs))
    for old in config.UPLOADS.glob(f"{ds}.*"):
        old.unlink()
    (config.UPLOADS / f"{ds}{ext}").write_bytes(data)
    load_dataset(ds, background=(ds == "retail2"))
    if STATE[ds]["status"] == "error":
        raise ApiError(STATE[ds]["error"], 400)
    return ok(dict(message="File validated and loaded", status=STATE[ds]["status"]))


@app.post("/api/reset/<ds>")
def reset(ds):
    if ds not in STATE:
        raise ApiError("Unknown dataset", 404)
    for old in config.UPLOADS.glob(f"{ds}.*"):
        old.unlink()
    load_dataset(ds, background=(ds == "retail2"))
    return ok(dict(message="Reset", status=STATE[ds]["status"]))


def init():
    config.UPLOADS.mkdir(parents=True, exist_ok=True)
    load_dataset("superstore", background=False)
    load_dataset("retail2", background=True)


init()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
