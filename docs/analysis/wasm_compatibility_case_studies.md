# WASM compatibility audit: combined Chicago case-study marimo notebook

Notebook: `notebooks/02_chicago_case_studies.py`  
Audit date: 2026-07-15  
Verdict: **FAIL for browser/WASM deployment; PASS for intended local batch execution**

## Reason

The notebook is intentionally a local reproducibility artifact. It imports the local
`chicagohealthmap` package, reads the frozen local Parquet artifact under
`outputs/frozen/`, and writes CSV/PNG artifacts under
`outputs/notebooks/chicago_case_studies/`. Those filesystem and editable-package
assumptions are incompatible with browser WASM notebooks unless the code and artifacts
are bundled or fetched from CORS-compatible URLs.

## Package report

| Package | WASM status | Notes |
| --- | --- | --- |
| marimo | OK | Available in marimo/Pyodide runtime. |
| numpy | OK | Pyodide built-in package. |
| pandas | OK | Pyodide built-in package. |
| pyarrow | OK | Listed in the Pyodide built-in package snapshot used by the skill. |
| pydantic | OK | Pyodide built-in package. |
| matplotlib | OK | Pyodide built-in package. |
| scipy | OK | Pyodide built-in package. |
| statsmodels | WARN | Not listed in the local Pyodide snapshot; verify wheel compatibility before browser use. |
| great-tables | WARN | Not listed in the local Pyodide snapshot; likely pure-Python/HTML-oriented but not verified here. |
| chicagohealthmap | FAIL | Local editable project package; not installable in browser unless packaged/bundled. |

## Code issues

| Pattern | Status | Recommendation |
| --- | --- | --- |
| Reads `outputs/frozen/chicago_case_studies_analytic.parquet` | FAIL for WASM | Bundle a small artifact or fetch it via URL if a browser version is ever needed. |
| Imports `chicagohealthmap.analysis.case_studies` | FAIL for WASM | Package the project module or inline a browser-safe subset for browser deployment. |
| Writes CSV and PNG outputs to `outputs/notebooks/chicago_case_studies/` | FAIL for WASM | Render inline only or provide browser download hooks. |
| Uses local `Path(__file__).resolve().parents[1]` project root | FAIL for WASM | Replace with an explicit asset URL/root for browser deployment. |

## Decision

No change is required for the current study deliverable. The notebook is designed for
local, auditable, top-to-bottom execution against frozen study artifacts, not for
marimo playground or static WASM export.
