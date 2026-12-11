# Insight Studio: Sales Forecasting and Growth Analysis

Separating real business growth from seasonality and one-off orders, with honest forecasting evaluation.

**Group 1 project (Data Mining, HITMS):** Nabeeha Noor, Hooriyah Amir Khuwaja, Shaharyar Ali Pathan, Muhammad Shahrooz.
**My contribution:** [write exactly which parts you built, e.g. modules, analyses, UI pages]

![Overview with the Growth Truth Meter](docs/overview.png)

![Forecast page](docs/forecast.png)

## Problem

A reported sales increase can mislead. A quarter may look 40% better only because of the usual seasonal peak, or because of a handful of huge bulk orders. Decision makers need to know how much of a change is real.

## Growth Truth Meter

Splits any reported growth into three parts: one-off bulk orders (value above the 99th-percentile order), seasonality (ratio to centred moving average) and genuine change.

Example on Superstore data: Oct-Dec 2017 sales rose **42.7%** against Jul-Sep 2017. Seasonality explains **+36.1 pts**, one-off bulk orders **+8.3 pts**, leaving **-1.6 pts** of genuine change. Verdict: "Seasonal bump".

## Forecasting results

Chronological split, no shuffling: train 2014-2016, test 2017, seed 42. Total monthly sales:

| Model | MAE | RMSE | MAE vs seasonal-naive |
|---|---|---|---|
| Seasonal-naive (baseline) | 15,468 | 18,986 | n/a |
| Moving average (baseline) | 26,606 | 31,209 | -72.0% |
| **Holt-Winters ETS** (own implementation) | **14,327** | 18,119 | **+7.4%** |
| Ridge on lag features | 16,178 | 19,304 | -4.6% |

The success criterion was a **10% lower MAE than seasonal-naive. It was not met** (best model +7.4%); the app reports this openly. Results per category and region are in `outputs/model_comparison.csv`.

## Other analyses

- **Profit and discounts:** Spearman correlation, discount ceilings, discount cap slider.
- **Segmentation:** K-Means customer and product segments, validated with silhouette score, ARI stability and a held-out check.
- **Anomalies:** robust z-score and Isolation Forest, with rule-based cause tags.
- **Actions:** recommendations with evidence, confidence and caveats.
- **Robustness lab and data quality:** cleaning log (9,993 clean rows; one exact duplicate removed).
- **Extras:** leaderboard, order explorer, what-if discount simulator (a scenario on stated assumptions, not a forecast), five colour themes.

## Run

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py      # main app
python run.py                       # optional Flask version, http://127.0.0.1:8000
python src/pipeline.py --seed 42    # regenerates tables and figures in outputs/
python tests/test_api.py            # API and truth-meter tests
```

The Superstore sample is in `data/raw/`. For a second dataset, place `online_retail_II.xlsx` (UCI) in `data/raw/` or upload it on the **Data and quality** page. First load takes 1-2 minutes.

## Limitations and ethics

- Superstore is a Tableau sample dataset (educational use only). Only 4 years of monthly history, so forecasts are indicative.
- Results are associations, not causal claims.
- Causes on anomalies are rule-based suggestions that a person must confirm.
- Customer IDs are pseudonymous; no personal data is added.

## AI assistance

AI assistance (Claude) was used for coding and drafting.

## Sources

Superstore: Kaggle "Superstore Dataset" (vivek468/superstore-dataset-final). Online Retail II: UCI Machine Learning Repository (CC BY 4.0).

## Tech

Python, pandas, NumPy, SciPy, scikit-learn, Matplotlib, Streamlit, Flask.
