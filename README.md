# ChatGPT CATSE Desktop — v3.0

Final integrated local Windows research workstation for NQ / ES / YM.

## Download
Open Actions, select the latest successful Build Windows App run, download the ChatGPT-CATSE-Windows artifact, extract it, and run ChatGPT CATSE.exe. Python is not required on the target PC.

## Workflow
Select one CSV per market. CSVs need a timestamp (preferably time (UTC)) and OHLCV columns. Configure the trailing signature window, stride, expanding walk-forward folds and assumed round-trip cost. Run the complete workflow and inspect Data Audit, Cross-Asset Structure, Walk-Forward Validation, OOS Diagnostics and Methodology. Export the full report as text.

## Included research
- UTC normalization, OHLCV audit, exact common timestamp alignment; no forward-fill.
- Return correlations and exploratory +/-5-bar lead/lag scan.
- Three-dimensional piecewise-linear path signature through order 3: 3 first-order, 9 second-order and 27 third-order coordinates.
- Antisymmetric second-order Levy-area terms for each market pair.
- NQ-only, cross-asset and CATSE signature model families.
- Regularized logistic regression with fold-local standardization.
- Expanding chronological walk-forward folds with target-horizon purge.
- AUC, balanced accuracy, Brier, log loss, directional return proxy, circular block bootstrap interval, circular-shift permutation diagnostic and Benjamini-Hochberg q-values.

## Important
At time t, predictors use trailing/present information only; target is future NQ close-to-close return over 5, 15 or 30 bars. Use 1-minute data if bars should equal minutes. Files stay on the local PC.

This is research software, not a trading signal or proof of profitability. The directional return statistic is a close-to-close proxy, not an execution simulator. Use multi-year synchronized contract-roll-aware data, separate RTH/ETH validation and a final untouched holdout. Statistical tests do not eliminate data-snooping risk.

GitHub Actions runs tests and builds the portable Windows executable on pushes to main.


## Trader Desk
The **Trader Desk** tab adds a pre-trade futures risk calculator, configurable daily loss / consecutive-loss guard, and a local SQLite trade journal. Defaults reflect a 0.5% risk-per-trade cap and 3:1 minimum reward/risk; the 1.5% daily loss and three-loss streak settings are editable starting guardrails, not universal recommendations. Contract tick specifications are prefilled for NQ/MNQ, ES/MES and YM/MYM but can be edited to match the exact instrument and broker. Enter round-trip costs (including estimated slippage) yourself. The journal is stored locally under the user's application data folder; no trades or account information are transmitted. The tool does not connect to a broker, stream quotes, or place orders.
