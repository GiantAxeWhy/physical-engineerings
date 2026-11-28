# ple-pi-neon

The V3.4 harness runs Pi 1.1.0 with `google-cloud/gemini-4-neon` for
Physical-Engineering’s Last Exam (PLE).

## How it works

1. **Solve.** Pi reads the task, starts file-heavy work with an `eng_inspect`
   inventory, and uses the relay to inspect the task container. It publishes an
   early valid baseline, sweeps governing sources atomically into requirement
   registers, preserves hard-constraint feasibility (`G=1`) when comparing
   lower-cost alternatives (`O'`), and runs a programmatic per-item/per-package
   matrix check before publishing. Numerical designs, revision packages and memos
   share the same entry point.
2. **Audit.** If the time and configuration gates permit, a fresh Pi session
   independently checks the final deliverables and the Solver’s submitted numbers,
   citations and conclusions against original evidence—including a programmatic
   per-item/per-package check of mandatory constraints and cross-file rollups.
   Its `write` and `edit` tools are disabled. MCP discovery and dispatch allow
   recognized read operations and tools annotated read-only, subject to
   destructive hints and mutation checks. Verification scripts and engineering
   tools use isolated `/tmp/_ple_audit/` scratch.
3. **Repair.** A pass requires a populated evidence row. A failing row overrides
   a passing footer. An unknown row or missing verdict can produce an
   inconclusive audit, which ends the run. A failure can trigger one surgical
   targeted fix using the remaining time, verifying no regressions on modified
   items before stopping cleanly. A terminal fix summary replaces the solver
   summary. A fatal provider error ends the run and preserves any completed
   summary.

### Engineering tools

`eng_inspect` indexes sources and ZIP members, finds cited text, clauses and tables,
lists drawing entities, measures separations, reads spreadsheet formulas and runs
live recalculations. Start with `inventory`, use the returned refs (e.g.
`f001::design/book.xlsx`), and pass `next_cursor` back as `cursor` for more rows.
For `measure`, supply entity IDs or JSON coordinate strings in `a` and `b`.
`threshold_m` is in metres. PDF `scale` is metres per PDF point.
`eng_view` returns a cropped PNG with optional entity labels. Page numbers start
at 1 and crop coordinates are normalized in display orientation.

The extension stages `eng_tools.py` on first use in each phase. Extraction and
rendering run in the task container. The helper uses installed engines and has
stdlib readers for Office XML, ASCII DXF and IFC placements. Missing capabilities,
unscaled PDF distances and unresolved exact geometry return UNKNOWN. Live recalculation
uses a fresh workbook copy and a separate LibreOffice profile for each conversion.
Results and temporary views use `/tmp/_ple_work/eng` or `/tmp/_ple_audit/eng`.

Large MCP catalogs expose `mcp_list_categories`, `mcp_search_tools`,
`mcp_get_tool_schema`, `mcp_call_tool` and `mcp_read_page`. Long meta-tool results
include a page ID and a character offset. Pages expire on eviction or task teardown.
Small catalogs expose upstream names through the same proxy. Model-facing text pages,
including continuation metadata, are capped at 16,000 serialized bytes. An unavailable
proxy or failed probe leaves the affected endpoint unavailable. Bash output above
24,000 characters is saved to a per-phase temporary log for paged reads.

## Configuration

| Environment variable | Default | Effect |
|---|---:|---|
| `THINKING` | `high` in the submission | Solver and fix effort. With no override, Claude and GLM default to `max` and other models to `high`. |
| `AUDIT_THINKING` | `medium` | Pi effort for the auditor. |
| `CONTEXT_WINDOW` | `1048576` | Context size for models outside Pi's catalog. |
| `MAX_OUTPUT_TOKENS` | `65536` | Output limit for models outside Pi's catalog. |
| `ENABLE_AUDIT` | `1` | Enable auditing when the task budget allows. |
| `AUDIT_MIN_TOTAL_SEC` | `900` | Minimum declared task budget for audit eligibility. Tasks with an unlimited budget are eligible. |
| `FORCE_AUDIT` | `0` | Bypass the total-budget threshold when auditing is enabled and use 30-second audit and fix minimums by default. |
| `MIN_AUDIT_SEC` | `300` | Minimum remaining seconds required to start an audit. |
| `MIN_FIX_SEC` | `240` | Minimum remaining seconds required to start a fix. |
| `MAX_FIX_ROUNDS` | `1` | Allow a targeted fix. Zero skips the audit unless forced. |
| `ENABLE_ENG_TOOLS` | `1` | Set to zero to omit both engineering tools and their prompt guide. |
| `MCP_SCHEMA_BYTE_LIMIT` | `120000` | Collapse probed catalogs when their combined serialized size exceeds this threshold. |
| `MCP_META_THRESHOLD` | `30` | Tool count above which an MCP catalog is collapsed. |

The Solver gets up to 70% of remaining time on audit-eligible tasks. When
the sequence fits, it reserves the audit and fix minimums plus 30 seconds per
handoff. Audit and fix budgets use the time remaining at phase start. Short smoke tasks use one solver pass with the starter's
adaptive shutdown reserve, up to 90 seconds. Pi uses streaming cache warming,
up to 15 retries, and a one-hour HTTP idle timeout.

The evaluator supplies the model URL and credentials. Gemini and Claude
fallback entries accept images. Pi sends discrete thinking levels for Gemini 3
Pro and Flash. Gemini 4 fallback entries use the native gateway's default effort.
[Pi 1.1.0 Google adapter](https://github.com/earendil-works/pi/blob/v1.1.0/packages/ai/src/api/google-shared.ts)

## Linux quick-start

From a Bash shell in the official PLE checkout alongside this repository, start
the kit's model proxy with a Vertex AI project that has access to the selected
model. The kit requests the bare model ID `gemini-4-neon` with the V3.4 submission.

```bash
gcloud auth application-default login
read -rp 'Vertex AI project ID: ' VERTEXAI_PROJECT
export VERTEXAI_PROJECT
export MODEL_PROXY_KEY="sk-$(openssl rand -hex 24)"
export MODEL_PROXY_URL="http://localhost:4000"

kit/model_proxy/start.sh &
proxy_pid=$!
```

Once the proxy has started, run the kit in the same shell.

```bash
uv run python -m kit check ../my-harness
```

For direct server development, use Node 22.19 or later and Python 3.12. From this
repository, with the local proxy running in the same shell:

```bash
npm ci --no-fund --no-audit
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

MODEL_NAME="gemini-4-neon" GOOGLE_GEMINI_BASE_URL="$MODEL_PROXY_URL" \
  GEMINI_API_KEY="$MODEL_PROXY_KEY" PORT=8765 .venv/bin/python serve.py
```

After installing the pinned dependencies, run the offline Pi loader check from this repository.

```bash
TASK_ENABLE_ENG_TOOLS=1 node --input-type=module <<'JS'
import assert from "node:assert/strict";
import { loadExtensions } from "./node_modules/@earendil-works/pi-coding-agent/dist/core/extensions/loader.js";
const { extensions, errors } = await loadExtensions(["./task-tools.ts"], process.cwd());
assert.deepEqual(errors, []);
for (const name of ["eng_inspect", "eng_view"]) assert(extensions[0].tools.has(name));
JS
```

The server speaks the PLE WebSocket protocol. Run offline unit tests with
`.venv/bin/python -m unittest discover -s tests -v`.
Stop the model proxy with `kill "$proxy_pid"` when finished.
