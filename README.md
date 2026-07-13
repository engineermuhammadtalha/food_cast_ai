 FoodCast AI – AI-Driven Food Supply Chain Forecasting


## HOW TO RUN (Windows)

### Step 1 – Open PowerShell in this folder
Right-click inside this folder → "Open in Terminal" or "Open PowerShell window here"

### Step 2 – Install dependencies (first time only)
```

pip install -r requirements.txt
```

### Step 3 – Run the app
```
streamlit run app.py
```

Browser opens at **http://localhost:8501**

---

## LOGIN CREDENTIALS

| Username | Password    | Role    |
|----------|-------------|---------|
| admin    | admin123    | Admin   |
| manager  | manager123  | Manager |
| staff    | staff123    | Staff   |

---

## QUICK TEST GUIDE (for viva)

1. Login → admin / admin123
2. Data Upload → Sample Data tab → click **Load Sample Data**
3. Dashboard → charts appear with Biryani, Karahi, Nihari etc.
4. Demand Prediction → pick item → pick model → click **Run**
5. Inventory Planning → click **Update & Generate Recommendations**
6. Visualization → explore Trend, Distribution, Summary tabs
7. Model Retraining → click **Retrain All Models**
8. User Management (admin only) → add a new user

---

## DATABASE
SQLite database **foodcast.db** is automatically created in this same folder
when you run the app for the first time. No setup needed.

---

## TECH STACK
- Python 3.9+
- Streamlit (web UI)
- Plotly (interactive charts)
- Scikit-learn, XGBoost, Statsmodels (ML models)
- SQLite (database)
- Pandas, NumPy (data processing)
