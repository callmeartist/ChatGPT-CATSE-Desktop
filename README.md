# ChatGPT CATSE Desktop

Windows desktop research workstation for the Cross-Asset Temporal Signature Engine (NQ / ES / YM).

## Download and run
1. Open **Actions** and select the latest successful **Build Windows App** run.
2. Download the `ChatGPT-CATSE-Windows` artifact, extract it, and run `ChatGPT CATSE.exe`.
3. Select your NQ, ES and YM CSV files and click **Run analysis**.

The first build is a portable Windows executable; no Python installation is required on the target laptop.

## Current scope
- Local CSV import with ALERTSIFY-style OHLCV columns
- UTC timestamp normalization and exact common-bar alignment
- Basic OHLCV quality audit
- Return correlation and exploratory ±5-bar lead/lag scan
- A normalized cumulative-path signed-area proxy
- Forward-return associations and plain-text report export

## Research integrity
This is an initial exploratory research tool, not a validated trading system. It does not yet implement a full purged walk-forward framework, bootstrap/permutation inference, FDR correction, realistic execution simulation, or contract-roll adjustment. No output should be interpreted as proof of a profitable edge.

## Data format
CSV with timestamp and OHLCV fields. Supported example: `time (UTC), open, high, low, close, volume`.
All inputs remain local to the computer. GitHub Actions builds the executable from source; the application does not upload market data.


Build pipeline: Windows portable executable is produced by GitHub Actions on pushes to `main`.
