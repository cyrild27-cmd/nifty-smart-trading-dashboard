# Stage 1 — Source Integrity and Module Dependency Audit

**Audit scope:** source archive supplied for the repaired build.  
**Deployment branch:** `repaired-build`  
**Application entry point:** `app_rebuilt.py`  
**Python runtime target:** 3.11

## Corrections implemented in this Stage 1 package

1. Updated README deployment instructions to use `repaired-build` and `app_rebuilt.py`.
2. Updated Codespaces open-file and launch configuration to use `app_rebuilt.py`.
3. Added `runtime.txt` pinning the Streamlit deployment runtime to Python 3.11, matching the Codespaces image.
4. Replaced the outdated partial-upload instructions with complete-build deployment instructions.
5. Centralised option expiry retrieval, option-chain retrieval, parsing and intelligence calculations through `options_engine.py`; the app now handles presentation and session storage.
6. Added a critical-module gate. If market data, technical, futures, options, signal, risk or chart modules fail to load, the app stops and reports a system-integrity failure. Optional module availability is shown separately.
7. Added automated source-integrity regression tests for these architectural and configuration requirements.

## Verification

Run from the project root:

```bash
python -m compileall -q .
python -m pytest -q
```

The test report in the release package records the actual result from the current audit environment.

## Known validation limits

- This is an offline source and dependency audit.
- No live Upstox API calls were made.
- No live Streamlit browser session was launched as part of the source-only test run.
- No claim is made about live market-data accuracy, signal profitability, or order execution.
- Live validation still requires the user to enter their own Upstox token locally after deployment.
- SQLite persistence on Streamlit Community Cloud remains subject to platform filesystem lifecycle limitations.

## Branch protection

Keep the original `main` branch unchanged. Deploy this package only to `repaired-build` with `app_rebuilt.py` as the main file.

## Results from the completed offline checks (8 December 2026)

- Python source files parsed: **21/21**.
- `compileall`: **passed**.
- Automated pytest suite: **18 passed**.
- Critical engine import checks: **passed** within the test suite.
- Codespaces configuration syntax: **valid JSONC after comment removal**.
- Streamlit package in the audit runtime: **not installed**. Therefore the app itself could not be launched or imported in this environment. This remains an explicit Stage 1 sign-off item for the user's deployment/Codespaces environment.

Additional options-engine data-integrity correction included with the integration: missing OI remains missing rather than being silently converted to zero, and zero/missing OI no longer creates false support or resistance levels. This is a narrow correction necessary to make the newly centralised options engine safe to integrate.
