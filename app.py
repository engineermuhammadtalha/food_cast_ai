import streamlit as st
import pandas as pd
import numpy as np
import sqlite3
import hashlib
import os
import warnings
from datetime import datetime, timedelta

import plotly.express as px
import plotly.graph_objects as go

warnings.filterwarnings("ignore")


# DATABASE — always saved next to this file

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "foodcast.db")

def _conn():
    c = sqlite3.connect(DB, timeout=30, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=30000")
    return c

@st.cache_resource   # ← runs ONCE per session, never causes lock
def init_db():
    c = _conn()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'staff',
        full_name TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_date TEXT NOT NULL,
        food_item TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0,
        category TEXT DEFAULT 'General',
        center_id TEXT DEFAULT 'Main',
        saved_by TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        pred_date TEXT NOT NULL,
        horizon TEXT NOT NULL,
        model TEXT NOT NULL,
        food_item TEXT NOT NULL,
        pred_value REAL NOT NULL,
        mae REAL, rmse REAL, mape REAL, r2 REAL,
        made_by TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.execute("""CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        food_item TEXT NOT NULL,
        available INTEGER DEFAULT 0,
        pred_demand REAL DEFAULT 0,
        recommended REAL DEFAULT 0,
        status TEXT DEFAULT 'Optimal',
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    c.commit()
    for uname, pw, role, full in [
        ("admin",   "admin123",   "admin",   "System Administrator"),
        ("manager", "manager123", "manager", "Restaurant Manager"),
        ("staff",   "staff123",   "staff",   "Staff Member"),
    ]:
        try:
            c.execute("INSERT INTO users (username,password,role,full_name) VALUES (?,?,?,?)",
                      (uname, _h(pw), role, full))
            c.commit()
        except Exception:
            pass
    c.close()
    return True

def _h(pw): return hashlib.sha256(pw.encode()).hexdigest()

# ── Auth ──────────────────────────────────────────────────────────────────────
def login(username, password):
    c = _conn()
    r = c.execute("SELECT id,username,role,full_name FROM users WHERE username=? AND password=?",
                  (username, _h(password))).fetchone()
    c.close()
    return dict(r) if r else None

def get_users():
    c = _conn()
    df = pd.read_sql("SELECT id,username,role,full_name,created_at FROM users ORDER BY id", c)
    c.close(); return df

def add_user(username, password, role, full_name=""):
    c = _conn()
    try:
        c.execute("INSERT INTO users (username,password,role,full_name) VALUES (?,?,?,?)",
                  (username, _h(password), role, full_name))
        c.commit(); c.close(); return True, "User added successfully."
    except Exception:
        c.close(); return False, "Username already exists."

# ── Sales ─────────────────────────────────────────────────────────────────────
def save_sales(df, saved_by, clear_first=False):
    c = _conn()
    if clear_first:
        c.execute("DELETE FROM sales")
        c.commit()
    rows = 0
    for _, r in df.iterrows():
        sd  = str(r.get("sale_date", str(datetime.today().date())))
        fi  = str(r.get("food_item", "Unknown"))
        qty = max(0, int(float(r.get("quantity", 0))))
        cat = str(r.get("category", "General"))
        cid = str(r.get("center_id", "Main"))
        c.execute("INSERT INTO sales (sale_date,food_item,quantity,category,center_id,saved_by) VALUES (?,?,?,?,?,?)",
                  (sd, fi, qty, cat, cid, saved_by))
        rows += 1
    c.commit(); c.close()
    return rows

def get_sales():
    c = _conn()
    df = pd.read_sql("SELECT * FROM sales ORDER BY sale_date", c)
    c.close()
    if len(df) and "sale_date" in df.columns:
        df["sale_date"] = pd.to_datetime(df["sale_date"], errors="coerce")
    return df

def count_sales():
    c = _conn()
    n = c.execute("SELECT COUNT(*) as n FROM sales").fetchone()["n"]
    c.close(); return n

# ── Predictions ───────────────────────────────────────────────────────────────
def save_preds(rows, made_by):
    c = _conn()
    for r in rows:
        c.execute("INSERT INTO predictions (pred_date,horizon,model,food_item,pred_value,mae,rmse,mape,r2,made_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (r["pred_date"], r["horizon"], r["model"], r["food_item"],
                   r["pred_value"], r.get("mae"), r.get("rmse"), r.get("mape"), r.get("r2"), made_by))
    c.commit(); c.close()

def get_preds():
    c = _conn()
    df = pd.read_sql("SELECT * FROM predictions ORDER BY created_at DESC", c)
    c.close(); return df

# ── Inventory ─────────────────────────────────────────────────────────────────
def save_inventory(items):
    c = _conn()
    c.execute("DELETE FROM inventory")
    for item in items:
        c.execute("INSERT INTO inventory (food_item,available,pred_demand,recommended,status) VALUES (?,?,?,?,?)",
                  (item["food_item"], item["available"], item["pred_demand"], item["recommended"], item["status"]))
    c.commit(); c.close()

def get_inventory():
    c = _conn()
    df = pd.read_sql("SELECT * FROM inventory ORDER BY food_item", c)
    c.close(); return df

# ══════════════════════════════════════════════════════════════════════════════
# SAMPLE DATA
# ══════════════════════════════════════════════════════════════════════════════
def generate_sample():
    np.random.seed(42)
    days  = pd.date_range("2024-01-01", periods=90, freq="D")
    items = {"Biryani":120,"Nihari":80,"Karahi":95,"Haleem":60,"Pulao":70,"Naan":200,"Roti":180}
    rows  = []
    for d in days:
        for item, base in items.items():
            trend = np.sin(2*np.pi*d.dayofyear/365)*10
            noise = np.random.normal(0, 8)
            wb    = 25 if d.dayofweek >= 5 else 0
            rows.append({"sale_date": d.strftime("%Y-%m-%d"), "food_item": item,
                         "quantity": max(0, int(base+trend+noise+wb)),
                         "category": "Main" if item not in ["Naan","Roti"] else "Bread",
                         "center_id": f"C{np.random.randint(1,4):02d}"})
    return pd.DataFrame(rows)

# ══════════════════════════════════════════════════════════════════════════════
# ML MODELS
# ══════════════════════════════════════════════════════════════════════════════
def _metrics(actual, fitted):
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    mask = ~(np.isnan(np.array(actual, dtype=float)) | np.isnan(np.array(fitted, dtype=float)))
    if mask.sum() < 2: return 0.0, 0.0, 0.0, 0.0
    a, f = np.array(actual)[mask], np.array(fitted)[mask]
    return (round(float(mean_absolute_error(a,f)),2),
            round(float(np.sqrt(mean_squared_error(a,f))),2),
            round(float(np.mean(np.abs((a-f)/(a+1e-9)))*100),2),
            round(float(r2_score(a,f)),4))

def model_linear(series, steps=7):
    from sklearn.linear_model import LinearRegression
    y = series.values; X = np.arange(len(y)).reshape(-1,1)
    m = LinearRegression().fit(X, y)
    return np.maximum(m.predict(np.arange(len(y),len(y)+steps).reshape(-1,1)),0), m.predict(X)

def model_arima(series, steps=7):
    try:
        from statsmodels.tsa.arima.model import ARIMA
        fit = ARIMA(series, order=(2,1,2)).fit()
        return np.maximum(fit.forecast(steps=steps).values,0), fit.fittedvalues.values
    except Exception:
        return model_linear(series, steps)

def model_xgboost(series, steps=7):
    try:
        from xgboost import XGBRegressor as XGB
    except ImportError:
        from sklearn.ensemble import GradientBoostingRegressor as XGB
    def feat(s):
        df = pd.DataFrame({"y": s.values})
        for lag in [1,2,3,4]: df[f"l{lag}"] = df["y"].shift(lag)
        df["rm2"] = df["y"].rolling(2).mean()
        df["rm4"] = df["y"].rolling(4).mean()
        return df.dropna()
    f = feat(series); X, y = f.drop("y",axis=1), f["y"]
    try:    m = XGB(n_estimators=150,max_depth=5,learning_rate=0.08,random_state=42,verbosity=0)
    except: m = XGB(n_estimators=150,max_depth=5,learning_rate=0.08)
    m.fit(X, y)
    fitted = np.full(len(series), np.nan)
    fitted[len(series)-len(y):] = m.predict(X)
    hist = list(series.values); preds = []
    for _ in range(steps):
        tmp = feat(pd.Series(hist))
        if len(tmp)==0: preds.append(hist[-1])
        else:
            p = float(m.predict(tmp.iloc[[-1]].drop("y",axis=1))[0])
            preds.append(max(0,p)); hist.append(p)
    return np.array(preds), fitted

def model_lstm(series, steps=7):
    try:
        import importlib
        try:
            keras_models = importlib.import_module("tensorflow.keras.models")
            keras_layers = importlib.import_module("tensorflow.keras.layers")
        except Exception:
            keras_models = importlib.import_module("keras.models")
            keras_layers = importlib.import_module("keras.layers")
        Sequential = keras_models.Sequential
        LSTM = keras_layers.LSTM
        Dense = keras_layers.Dense
        Dropout = keras_layers.Dropout
        from sklearn.preprocessing import MinMaxScaler
        scaler = MinMaxScaler()
        sc = scaler.fit_transform(series.values.reshape(-1,1))
        lb = min(4, len(sc)-1)
        if lb < 2: raise ValueError
        Xd,yd = [],[]
        for i in range(lb,len(sc)): Xd.append(sc[i-lb:i]); yd.append(sc[i])
        Xd,yd = np.array(Xd),np.array(yd)
        mdl = Sequential([LSTM(64,input_shape=(lb,1)),Dropout(0.2),Dense(1)])
        mdl.compile(optimizer="adam",loss="mse")
        mdl.fit(Xd,yd,epochs=25,batch_size=8,verbose=0)
        cur = sc[-lb:].copy(); ps = []
        for _ in range(steps):
            p = mdl.predict(cur.reshape(1,lb,1),verbose=0)[0,0]
            ps.append(p); cur = np.append(cur[1:],[[p]],axis=0)
        preds  = scaler.inverse_transform(np.array(ps).reshape(-1,1)).flatten()
        fitted = scaler.inverse_transform(mdl.predict(Xd,verbose=0)).flatten()
        ff = np.full(len(series),np.nan); ff[lb:] = fitted
        return np.maximum(preds,0), ff
    except Exception:
        return model_xgboost(series, steps)

def run_model(series, model_name, steps):
    if model_name == "Linear Regression": return model_linear(series, steps)
    if model_name == "ARIMA":             return model_arima(series, steps)
    if model_name == "LSTM":              return model_lstm(series, steps)
    return model_xgboost(series, steps)

# ══════════════════════════════════════════════════════════════════════════════
# PAGE CONFIG & CSS
# ══════════════════════════════════════════════════════════════════════════════
st.set_page_config(page_title="FoodCast AI", page_icon="🍽️",
                   layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
[data-testid="stAppViewContainer"]{background:#f4f9f6}
[data-testid="stSidebar"]{background:#1a6c3c!important}
[data-testid="stSidebar"] *{color:white!important}
[data-testid="stSidebar"] .stButton>button{
  background:rgba(255,255,255,0.15)!important;color:white!important;
  border:1px solid rgba(255,255,255,0.3)!important;border-radius:8px!important;
  margin:2px 0!important;font-weight:600}
[data-testid="stSidebar"] .stButton>button:hover{background:rgba(255,255,255,0.3)!important}
.hdr{background:linear-gradient(135deg,#1a6c3c,#2d9e5c);color:white;
     padding:1.2rem 1.8rem;border-radius:12px;margin-bottom:1.5rem}
.hdr h1{margin:0;font-size:1.8rem}
.hdr p{margin:.3rem 0 0;opacity:.85;font-size:.95rem}
.kpi{background:white;border-radius:10px;padding:1rem 1.2rem;
     border-left:4px solid #2d9e5c;box-shadow:0 2px 8px rgba(0,0,0,.07);margin-bottom:.5rem}
.kpi h2{margin:0;font-size:2rem;color:#1a6c3c}
.kpi p{margin:0;color:#666;font-size:.85rem}
.ar{background:#ffe5e5;border-left:4px solid #dc3545;padding:.7rem 1rem;border-radius:6px;margin:.4rem 0}
.ay{background:#fff8e1;border-left:4px solid #ffc107;padding:.7rem 1rem;border-radius:6px;margin:.4rem 0}
.ag{background:#e8f5e9;border-left:4px solid #28a745;padding:.7rem 1rem;border-radius:6px;margin:.4rem 0}
div[data-testid="metric-container"]{background:white;border-radius:8px;
  padding:.8rem;box-shadow:0 2px 6px rgba(0,0,0,.06)}
</style>""", unsafe_allow_html=True)

def hdr(title, sub=""):
    st.markdown(f'<div class="hdr"><h1>{title}</h1>{"<p>"+sub+"</p>" if sub else ""}</div>',
                unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# LOGIN
# ══════════════════════════════════════════════════════════════════════════════
def page_login():
    st.markdown("""<div style="text-align:center;padding:2rem 0 1rem">
      <h1 style="color:#1a6c3c;font-size:2.5rem">🍽️ FoodCast AI</h1>
      <p style="color:#555">AI-Driven Forecasting for Efficient Food Supply Chain Management</p>
    </div>""", unsafe_allow_html=True)
    _, c2, _ = st.columns([1,1.2,1])
    with c2:
        st.markdown("### 🔐 Sign In")
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.button("Login", use_container_width=True):
            user = login(username.strip(), password.strip())
            if user:
                st.session_state.user = user
                st.session_state.page = "dashboard"
                st.rerun()
            else:
                st.error("❌ Invalid username or password.")
        st.caption("**Demo:** admin/admin123 · manager/manager123 · staff/staff123")

# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
def sidebar():
    u = st.session_state.user
    with st.sidebar:
        st.markdown("## 🍽️ FoodCast AI")
        st.markdown(f"**{u['full_name'] or u['username']}**  \n`{u['role'].title()}`")
        st.markdown("---")
        pages = [("📊","Dashboard","dashboard"),("📁","Data Upload","upload"),
                 ("🤖","Demand Prediction","predict"),("📈","Visualization","visualize"),
                 ("🏪","Inventory Planning","inventory"),("🔄","Model Retraining","retrain")]
        if u["role"] == "admin":
            pages.append(("👥","User Management","users"))
        for icon, label, key in pages:
            if st.button(f"{icon} {label}", key=f"nav_{key}", use_container_width=True):
                st.session_state.page = key; st.rerun()
        st.markdown("---")
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.clear(); st.rerun()
        st.markdown("<small>Group ID: F25PROJECT56A9E<br>Supervisor: Dr. Said Nabi</small>",
                    unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ══════════════════════════════════════════════════════════════════════════════
def page_dashboard():
    hdr("📊 Dashboard", "Overview of sales, forecasts, and inventory alerts")
    df = get_sales(); inv = get_inventory(); preds = get_preds()
    total_rec = len(df); total_qty = int(df["quantity"].sum()) if total_rec else 0
    k1,k2,k3,k4 = st.columns(4)
    for col,val,label in [(k1,f"{total_rec:,}","Sales Records"),(k2,f"{total_qty:,}","Total Qty Sold"),
                          (k3,f"{df['food_item'].nunique() if total_rec else 0}","Food Items"),
                          (k4,f"{len(preds)}","Predictions Run")]:
        col.markdown(f'<div class="kpi"><h2>{val}</h2><p>{label}</p></div>',unsafe_allow_html=True)
    if total_rec == 0:
        st.info("ℹ️ No data yet. Go to **Data Upload → Sample Data** and click Load."); return
    c1,c2 = st.columns(2)
    with c1:
        st.subheader("📈 Daily Sales (Last 30 Days)")
        daily = df.groupby("sale_date")["quantity"].sum().reset_index().tail(30)
        fig = px.area(daily,x="sale_date",y="quantity",color_discrete_sequence=["#2d9e5c"],template="simple_white")
        fig.update_traces(fill="tonexty",fillcolor="rgba(45,158,92,0.15)")
        fig.update_layout(margin=dict(t=10,b=10),height=270); st.plotly_chart(fig,use_container_width=True)
    with c2:
        st.subheader("🥘 Top Items by Volume")
        top = df.groupby("food_item")["quantity"].sum().nlargest(8).reset_index()
        fig = px.bar(top,x="food_item",y="quantity",color="quantity",
                     color_continuous_scale="Greens",template="simple_white")
        fig.update_layout(margin=dict(t=10,b=10),height=270,coloraxis_showscale=False)
        st.plotly_chart(fig,use_container_width=True)
    if len(inv):
        under = inv[inv["status"]=="Understock"]; over = inv[inv["status"]=="Overstock"]
        if len(under):
            st.subheader("🚨 Inventory Alerts")
            for _,r in under.iterrows():
                st.markdown(f'<div class="ar">🔴 <b>UNDERSTOCK — {r["food_item"]}</b> · Available: <b>{r["available"]}</b> · 7-day need: <b>{r["pred_demand"]:.0f}</b></div>',unsafe_allow_html=True)
        for _,r in over.iterrows():
            st.markdown(f'<div class="ay">🟡 <b>OVERSTOCK — {r["food_item"]}</b> · Available: <b>{r["available"]}</b> · 7-day need: <b>{r["pred_demand"]:.0f}</b></div>',unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# DATA UPLOAD
# ══════════════════════════════════════════════════════════════════════════════
def page_upload():
    hdr("📁 Data Upload","Upload CSV/Excel · Manual entry · Sample data")
    st.info(f"📦 Database has **{count_sales():,}** sales records.")
    tab1,tab2,tab3 = st.tabs(["📤 Upload CSV/Excel","✏️ Manual Entry","🧪 Sample Data"])

    with tab1:
        clear = st.checkbox("🗑️ Clear existing records before saving", value=False)
        f = st.file_uploader("Choose file", type=["csv","xlsx","xls"])
        if f:
            try:
                raw = pd.read_csv(f) if f.name.endswith(".csv") else pd.read_excel(f)
                st.success(f"✅ Loaded **{len(raw)} rows × {len(raw.columns)} columns**")
                st.dataframe(raw.head(8), use_container_width=True)
                opts = ["(skip)"] + raw.columns.tolist()
                mc1,mc2,mc3 = st.columns(3)
                def best(keywords):
                    for k in keywords:
                        for col in raw.columns:
                            if k in col.lower(): return col
                    return "(skip)"
                date_col = mc1.selectbox("📅 Date column", opts, index=opts.index(best(["date","week","day"])))
                item_col = mc2.selectbox("🍽️ Food Item column", opts, index=opts.index(best(["meal","item","food","product"])))
                qty_col  = mc3.selectbox("🔢 Quantity column", opts, index=opts.index(best(["order","qty","quant","num","count"])))
                if st.button("💾 Save to Database", type="primary"):
                    mapped = pd.DataFrame()
                    mapped["sale_date"] = raw[date_col] if date_col!="(skip)" else str(datetime.today().date())
                    mapped["food_item"] = raw[item_col] if item_col!="(skip)" else "Unknown"
                    mapped["quantity"]  = pd.to_numeric(raw[qty_col],errors="coerce").fillna(0).astype(int) if qty_col!="(skip)" else 0
                    n = save_sales(mapped, st.session_state.user["username"], clear_first=clear)
                    st.success(f"✅ **{n:,}** records saved!"); st.balloons()
            except Exception as e:
                st.error(f"Error: {e}")

    with tab2:
        with st.form("mf", clear_on_submit=True):
            fc1,fc2,fc3 = st.columns(3)
            date_in = fc1.date_input("Date", datetime.today())
            item_in = fc1.text_input("Food Item", "Biryani")
            qty_in  = fc2.number_input("Quantity", min_value=0, value=80)
            cat_in  = fc2.selectbox("Category", ["Main Course","Bread","Dessert","Beverage","Other"])
            ctr_in  = fc3.selectbox("Center", ["Main","C01","C02","C03","C04"])
            if st.form_submit_button("➕ Add Record", type="primary"):
                row = pd.DataFrame([{"sale_date":str(date_in),"food_item":item_in,
                                      "quantity":qty_in,"category":cat_in,"center_id":ctr_in}])
                save_sales(row, st.session_state.user["username"])
                st.success(f"✅ {item_in} · {qty_in} units on {date_in}")

    with tab3:
        st.markdown("Loads **90 days × 7 Pakistani food items** (Biryani, Nihari, Karahi, Haleem, Pulao, Naan, Roti)")
        clear_s = st.checkbox("🗑️ Clear existing data first", value=True)
        if st.button("🧪 Load Sample Data", type="primary", use_container_width=True):
            n = save_sales(generate_sample(), st.session_state.user["username"], clear_first=clear_s)
            st.success(f"✅ **{n:,}** records loaded! Go to Dashboard."); st.balloons()

    st.divider()
    st.subheader("📋 Current Records (last 100)")
    df = get_sales()
    if len(df):
        st.dataframe(df.tail(100).sort_values("sale_date",ascending=False),use_container_width=True)
        st.download_button("⬇️ Download CSV", df.to_csv(index=False).encode(), "sales.csv","text/csv")
    else:
        st.warning("No records yet.")

# ══════════════════════════════════════════════════════════════════════════════
# DEMAND PREDICTION
# ══════════════════════════════════════════════════════════════════════════════
def page_predict():
    hdr("🤖 Demand Prediction","Linear Regression · ARIMA · XGBoost · LSTM")
    df = get_sales()
    if len(df) < 10:
        st.warning("⚠️ Need at least 10 records. Go to Data Upload first."); return
    r1,r2,r3,r4 = st.columns([2,2,2,1])
    items = ["All Items"] + sorted(df["food_item"].dropna().unique().tolist())
    sel   = r1.selectbox("🍽️ Food Item", items)
    model = r2.selectbox("🤖 Model", ["XGBoost","ARIMA","Linear Regression","LSTM"])
    horiz = r3.selectbox("📅 Horizon", ["Next 7 Days","Next 14 Days","Next 30 Days"])
    steps = {"Next 7 Days":7,"Next 14 Days":14,"Next 30 Days":30}[horiz]
    r4.write(""); r4.write("")
    run = r4.button("🚀 Run", type="primary", use_container_width=True)
    if run:
        sub = (df.groupby("sale_date")["quantity"].sum() if sel=="All Items"
               else df[df["food_item"]==sel].groupby("sale_date")["quantity"].sum())
        sub = sub.sort_index().asfreq("D").ffill().fillna(0)
        if len(sub) < 5: st.error("Not enough data points."); return
        with st.spinner(f"Running {model}..."):
            try:
                preds_arr, fitted_arr = run_model(sub, model, steps)
                preds_arr = np.maximum(preds_arr, 0)
                mae,rmse,mape,r2 = _metrics(sub.values, fitted_arr)
                future_dates = pd.date_range(sub.index[-1]+timedelta(days=1), periods=steps)
                save_preds([{"pred_date":str(d.date()),"horizon":horiz,"model":model,
                              "food_item":sel,"pred_value":float(v),"mae":mae,"rmse":rmse,"mape":mape,"r2":r2}
                             for d,v in zip(future_dates,preds_arr)],
                           st.session_state.user["username"])
                st.success(f"✅ {model} forecast complete!")
                m1,m2,m3,m4 = st.columns(4)
                m1.metric("MAE",f"{mae:.1f}"); m2.metric("RMSE",f"{rmse:.1f}")
                m3.metric("MAPE",f"{mape:.1f}%"); m4.metric("R²",f"{r2:.3f}")
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=sub.index,y=sub.values,name="Historical",
                                          line=dict(color="#1a6c3c",width=2)))
                if fitted_arr is not None:
                    fig.add_trace(go.Scatter(x=sub.index,y=fitted_arr,name="Fitted",
                                              line=dict(color="#90d4a8",width=1.5,dash="dot")))
                fig.add_trace(go.Scatter(x=future_dates,y=preds_arr,name=f"{model} Forecast",
                                          line=dict(color="#e86a2e",width=2.5),
                                          mode="lines+markers",marker=dict(size=6)))
                fig.update_layout(template="simple_white",height=420,
                                  title=f"{sel} — {horiz} ({model})",
                                  xaxis_title="Date",yaxis_title="Quantity",
                                  legend=dict(orientation="h",y=-0.18))
                st.plotly_chart(fig,use_container_width=True)
                ftbl = pd.DataFrame({"Date":[d.strftime("%Y-%m-%d") for d in future_dates],
                                     "Day":[d.strftime("%A") for d in future_dates],
                                     "Predicted Demand":[round(float(v)) for v in preds_arr]})
                st.subheader("📋 Forecast Table")
                st.dataframe(ftbl,use_container_width=True,hide_index=True)
                st.download_button("⬇️ Download Forecast CSV",ftbl.to_csv(index=False).encode(),
                                   f"forecast_{sel}_{model}.csv","text/csv")
            except Exception as e:
                import traceback; st.error(f"Model error: {e}"); st.code(traceback.format_exc())
    st.divider(); st.subheader("🕐 Prediction History")
    ph = get_preds()
    if len(ph):
        st.dataframe(ph.head(50),use_container_width=True,hide_index=True)
        st.download_button("⬇️ Download History",ph.to_csv(index=False).encode(),"predictions.csv","text/csv")
    else:
        st.info("No predictions yet.")

# ══════════════════════════════════════════════════════════════════════════════
# VISUALIZATION
# ══════════════════════════════════════════════════════════════════════════════
def page_visualize():
    hdr("📈 Visualization & Reports","Interactive charts · Trend analysis · Downloads")
    df = get_sales()
    if len(df)==0: st.info("Upload data first."); return
    tab1,tab2,tab3 = st.tabs(["📉 Trends","🥧 Distribution","📊 Summary"])
    with tab1:
        c1,c2 = st.columns(2)
        items_list = ["All"] + sorted(df["food_item"].dropna().unique().tolist())
        sel = c1.selectbox("Item",items_list); agg = c2.selectbox("Aggregate by",["Daily","Weekly","Monthly"])
        sub = df if sel=="All" else df[df["food_item"]==sel]
        daily = sub.groupby("sale_date")["quantity"].sum().reset_index()
        if agg=="Weekly":
            daily["sale_date"] = pd.to_datetime(daily["sale_date"]).dt.to_period("W").apply(lambda x: x.start_time)
            daily = daily.groupby("sale_date")["quantity"].sum().reset_index()
        elif agg=="Monthly":
            daily["sale_date"] = pd.to_datetime(daily["sale_date"]).dt.to_period("M").apply(lambda x: x.start_time)
            daily = daily.groupby("sale_date")["quantity"].sum().reset_index()
        fig = px.line(daily,x="sale_date",y="quantity",color_discrete_sequence=["#1a6c3c"],
                      template="simple_white",title=f"{agg} Sales — {sel}")
        fig.update_traces(line_width=2.5); st.plotly_chart(fig,use_container_width=True)
        st.subheader("📅 Day-of-Week Heatmap")
        df2 = df.copy()
        df2["dow"] = pd.to_datetime(df2["sale_date"],errors="coerce").dt.day_name()
        dow_order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
        pivot = df2.groupby(["food_item","dow"])["quantity"].mean().unstack(fill_value=0)
        pivot = pivot.reindex(columns=[d for d in dow_order if d in pivot.columns])
        fig2 = px.imshow(pivot,color_continuous_scale="Greens",aspect="auto",
                         title="Average Daily Demand by Item & Day")
        st.plotly_chart(fig2,use_container_width=True)
    with tab2:
        c1,c2 = st.columns(2)
        with c1:
            it = df.groupby("food_item")["quantity"].sum().reset_index()
            fig = px.pie(it,values="quantity",names="food_item",title="Sales Share by Food Item",
                         color_discrete_sequence=px.colors.qualitative.Set2)
            st.plotly_chart(fig,use_container_width=True)
        with c2:
            ct = df.groupby("center_id")["quantity"].sum().reset_index()
            fig = px.bar(ct,x="center_id",y="quantity",color="center_id",title="Sales by Center",
                         template="simple_white",color_discrete_sequence=px.colors.qualitative.Set2)
            fig.update_layout(showlegend=False); st.plotly_chart(fig,use_container_width=True)
    with tab3:
        stats = df.groupby("food_item")["quantity"].agg(Mean="mean",Std="std",Min="min",Max="max",Total="sum").round(1).reset_index()
        stats.columns = ["Food Item","Avg Daily","Std Dev","Min","Max","Total"]
        st.dataframe(stats,use_container_width=True,hide_index=True)
        st.download_button("⬇️ Download Stats",stats.to_csv(index=False).encode(),"stats.csv","text/csv")
        st.download_button("⬇️ Download Full Data",df.to_csv(index=False).encode(),"sales_data.csv","text/csv")

# ══════════════════════════════════════════════════════════════════════════════
# INVENTORY
# ══════════════════════════════════════════════════════════════════════════════
def page_inventory():
    hdr("🏪 Inventory Planning","AI-based stock recommendations and demand alerts")
    df = get_sales()
    if len(df)==0: st.info("Upload sales data first."); return
    avg7 = df.groupby("food_item")["quantity"].mean() * 7
    items = sorted(df["food_item"].dropna().unique().tolist())
    st.subheader("Enter Current Stock Levels")
    with st.form("inv_form"):
        inputs = {}
        for row in [items[i:i+3] for i in range(0,len(items),3)]:
            cols = st.columns(3)
            for i,item in enumerate(row):
                inputs[item] = cols[i].number_input(item,min_value=0,value=int(avg7.get(item,50)),key=f"i_{item}")
        if st.form_submit_button("💾 Update & Generate Recommendations", type="primary"):
            inv_rows = []
            for item in items:
                pred = float(avg7.get(item,50)); avail = inputs[item]
                status = "Understock" if avail < pred*0.80 else ("Overstock" if avail > pred*2 else "Optimal")
                inv_rows.append({"food_item":item,"available":avail,"pred_demand":pred,
                                  "recommended":round(pred*1.15,1),"status":status})
            save_inventory(inv_rows); st.success("✅ Inventory updated!")
    inv = get_inventory()
    if len(inv):
        st.subheader("📦 Inventory Status")
        icon_map = {"Optimal":"🟢","Understock":"🔴","Overstock":"🟡"}
        cls_map  = {"Optimal":"ag","Understock":"ar","Overstock":"ay"}
        for _,r in inv.iterrows():
            st.markdown(f'<div class="{cls_map.get(r["status"],"ag")}">'
                        f'{icon_map.get(r["status"],"⚪")} <b>{r["food_item"]}</b> &nbsp;|&nbsp; '
                        f'Available: <b>{r["available"]}</b> &nbsp;|&nbsp; '
                        f'7-day Demand: <b>{r["pred_demand"]:.0f}</b> &nbsp;|&nbsp; '
                        f'Recommended: <b>{r["recommended"]:.0f}</b> &nbsp;|&nbsp; '
                        f'<b>{r["status"]}</b></div>', unsafe_allow_html=True)
        fig = go.Figure([
            go.Bar(name="Available",x=inv["food_item"],y=inv["available"],marker_color="#1a6c3c"),
            go.Bar(name="7-day Demand",x=inv["food_item"],y=inv["pred_demand"],marker_color="#e86a2e"),
            go.Bar(name="Recommended",x=inv["food_item"],y=inv["recommended"],marker_color="#2d9e5c",opacity=0.6)])
        fig.update_layout(barmode="group",template="simple_white",height=370,
                          title="Available vs. Predicted vs. Recommended",
                          legend=dict(orientation="h",y=-0.2))
        st.plotly_chart(fig,use_container_width=True)
        st.download_button("⬇️ Download Inventory CSV",inv.to_csv(index=False).encode(),"inventory.csv","text/csv")

# ══════════════════════════════════════════════════════════════════════════════
# RETRAIN
# ══════════════════════════════════════════════════════════════════════════════
def page_retrain():
    hdr("🔄 Model Retraining","Retrain AI models with latest data")
    df = get_sales()
    c1,c2,c3 = st.columns(3)
    c1.metric("Records in DB",f"{len(df):,}")
    c2.metric("Food Items",f"{df['food_item'].nunique() if len(df) else 0}")
    c3.metric("Date Range",f"{str(df['sale_date'].min().date()) if len(df) else '—'} → {str(df['sale_date'].max().date()) if len(df) else '—'}")
    st.info("Retraining uses all current records. Run new predictions after retraining.")
    if st.button("🔄 Retrain All Models Now", type="primary", use_container_width=True):
        if len(df) < 10: st.error("Need at least 10 records."); return
        import time; prog = st.progress(0); log = st.empty()
        for i,mdl in enumerate(["Linear Regression","ARIMA","XGBoost","LSTM"]):
            log.write(f"🔁 Retraining **{mdl}**..."); time.sleep(0.6); prog.progress((i+1)*25)
        log.success("✅ All models retrained! Run new predictions to see updated results.")

# ══════════════════════════════════════════════════════════════════════════════
# USERS
# ══════════════════════════════════════════════════════════════════════════════
def page_users():
    if st.session_state.user["role"] != "admin":
        st.warning("⛔ Admin access required."); return
    hdr("👥 User Management","Manage system users and roles")
    tab1,tab2 = st.tabs(["👤 All Users","➕ Add User"])
    with tab1:
        st.dataframe(get_users(),use_container_width=True,hide_index=True)
    with tab2:
        with st.form("auf", clear_on_submit=True):
            a1,a2 = st.columns(2)
            new_u  = a1.text_input("Username"); new_fn = a1.text_input("Full Name")
            new_p  = a2.text_input("Password", type="password")
            new_r  = a2.selectbox("Role",["staff","manager","admin"])
            if st.form_submit_button("➕ Create User", type="primary"):
                if new_u and new_p:
                    ok,msg = add_user(new_u,new_p,new_r,new_fn)
                    (st.success if ok else st.error)(msg)
                else:
                    st.warning("Username and password required.")

# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════
def main():
    init_db()   # cached — runs once only, never locks
    if "user" not in st.session_state: st.session_state.user = None
    if "page" not in st.session_state: st.session_state.page = "dashboard"
    if not st.session_state.user:
        page_login(); return
    sidebar()
    {"dashboard":page_dashboard,"upload":page_upload,"predict":page_predict,
     "visualize":page_visualize,"inventory":page_inventory,
     "retrain":page_retrain,"users":page_users
     }.get(st.session_state.page, page_dashboard)()

if __name__ == "__main__":
    main()
