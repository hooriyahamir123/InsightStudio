**Insight Studio – Sales Forecasting & Growth Analysis**

A data analytics and forecasting project built using Python, Pandas, Scikit-learn, and Streamlit. This project analyzes Superstore sales data to distinguish genuine business growth from seasonal patterns and one-off bulk orders.

It compares four forecasting methods using a chronological train-test split (2014–2016 training, 2017 testing), evaluates customer segmentation using K-Means, and detects unusual sales patterns through Robust Z-Score and Isolation Forest.

**Key Highlights:**
- Compared four sales forecasting methods.
- Developed a Growth Truth Meter to analyze sales growth.
- Evaluated forecasting performance using MAE.
- Achieved a 7.4% MAE improvement over the seasonal-naive baseline using Holt-Winters.
- Validated customer segments using Silhouette Score and ARI stability.
- Detected sales anomalies using statistical and machine learning methods.
- Built an interactive Streamlit dashboard.

**Tech Stack:** Python, Pandas, Scikit-learn, Streamlit

**Dataset:** Superstore Sales Dataset

**Team Project:** Developed collaboratively by a team of four.

**Limitations:** Forecasts are indicative due to only four years of monthly data. Findings represent associations, not causal relationships.
