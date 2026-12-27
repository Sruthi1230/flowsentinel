# FlowSentinel

Predict integration flow failures before they reach production.

FlowSentinel reads a MuleSoft flow (Mule 4 XML) and predicts which known failure patterns it contains, such as a missing error handler, unbounded retries, or a hardcoded credential. It is meant to run as a pull-request check, before deployment.

## Why

Most tooling helps you build a flow or debug it after it fails. FlowSentinel reviews a flow before it ships. It is meant to complement build-time assistants such as MuleSoft Vibes, not replace them.

## How it works

1. **Parse.** Each flow becomes a graph (elements are nodes; parent, sequence and reference links are edges) with a feature vector per node. Unknown connectors still get usable features: a structural category, a hashed identity and hashed attribute names.
2. **Graph network (pure NumPy).** Two message-passing layers, pooled into a flow-level vector, with a multi-label head over 18 fault types. Forward pass, backpropagation (gradient-checked against numerical gradients) and Adam are all written by hand.
3. **Code model (in progress).** A fine-tuned CodeBERT reads text snippets (DataWeave, SOQL) for faults that are invisible in the structure.
4. **Retrieval and agent (planned).** Retrieval over past incidents and an agent that explains findings and proposes fixes.

## Status

- [x] Synthetic data pipeline: 60+ element types, 18 fault types, plugin registry for new faults
- [x] Graph network and baseline, 3-seed evaluation
- [ ] Code model for text-based faults
- [ ] Retrieval over incident history
- [ ] Agent, API and pull-request check

## Results: graph network

Evaluation uses 150 base flows with 30 faulty or clean variants each (4,500 samples). Splits are made by base flow (70/15/15), so no variant of a test flow is ever seen in training. Everything below is mean ± std over 3 seeds, and each seed uses a different split. The baseline is the same model without message passing.

| Model | Macro-F1 | Any-fault precision | Any-fault recall | Any-fault F1 |
|---|---|---|---|---|
| Baseline (no message passing) | 0.755 ± 0.072 | 0.891 ± 0.018 | 0.824 ± 0.051 | 0.855 ± 0.020 |
| **Graph network (2 layers)** | **0.881 ± 0.014** | **0.990 ± 0.014** | **0.923 ± 0.021** | **0.955 ± 0.004** |

- The graph network beats the baseline on macro-F1 on **all three seeds** (+0.110, +0.193, +0.075), and its variance across splits is much smaller.
- "Any fault" asks whether a flow should be flagged at all. Flagging every flow would give 0.606 precision (the share of faulty flows in the test sets), so 0.990 shows that the model really separates clean from faulty flows.
- Message passing matters most where the signal is one changed value or one missing attribute among many nodes, for example `excessive_retries` (0.49 to 0.98), `file_overwrite` (0.52 to 0.97), `sftp_no_host_verification` (0.57 to 0.98) and `scatter_gather_no_timeout` (0.61 to 1.00).

### Per-fault F1 (mean over 3 seeds)

| Fault | Baseline | Graph network |
|---|---|---|
| batch_unlimited_failures | 0.945 | 0.915 |
| error_swallowed | 1.000 | 1.000 |
| excessive_retries | 0.486 | 0.975 |
| file_overwrite | 0.522 | 0.970 |
| hardcoded_credentials | 1.000 | 0.975 |
| insecure_protocol | 0.994 | 0.997 |
| missing_error_handler | 0.909 | 0.996 |
| missing_reconnection | 0.886 | 1.000 |
| missing_timeout | 0.791 | 0.997 |
| mq_missing_ack | 1.000 | 0.889 |
| objectstore_no_ttl | 1.000 | 1.000 |
| parallel_foreach_unbounded | 0.850 | 0.952 |
| payload_logging | 0.809 | 0.964 |
| scatter_gather_no_timeout | 0.611 | 1.000 |
| schema_mismatch | 0.150 | 0.141 |
| sfdc_unbounded_query | 0.071 | 0.108 |
| sftp_no_host_verification | 0.572 | 0.980 |
| unbounded_retry | 1.000 | 1.000 |

Small differences on rarely occurring faults (`mq_missing_ack`, `batch_unlimited_failures`, `objectstore_no_ttl`) are within noise: each has only 10 to 32 positives across the three test splits.

`schema_mismatch` and `sfdc_unbounded_query` stay near 0.1 for both models because their only signal is text inside an element (a DataWeave script, a SOQL string), which a structural model cannot see. These two are the target of the code model.

## Limitations

- **The faults are synthetic.** They are injected into generated flows by rules, and the clean flows are very regular. Scores on real production flows will be lower. Real flows and real incident data are needed to measure that.
- **Only 18 fault types are trained.** New faults need an injector (one file in `src/flowsentinel/injectors/custom/`), a row in `docs/fault_taxonomy.md` and a regenerated dataset. Unseen connectors still receive generic features, and `novelty.py` reports elements never seen in training together with connector-agnostic rule findings, but the trained models only predict the labels they were trained on.
- **Three seeds is a small sample.** Report the spread, not just the mean.

## Reproduce

```bash
pip install -e .
python scripts/make_base_flows.py --count 150
python scripts/make_dataset.py --per-flow 30
pytest -q

# baseline and graph network, three seeds
python scripts/train_gnn.py --tag baseline_s0 --layers 0 --epochs 150 --patience 20 --seed 0 --rebuild
python scripts/train_gnn.py --tag baseline_s1 --layers 0 --epochs 150 --patience 20 --seed 1
python scripts/train_gnn.py --tag baseline_s2 --layers 0 --epochs 150 --patience 20 --seed 2
python scripts/train_gnn.py --tag gnn_s0 --layers 2 --epochs 150 --patience 20 --seed 0
python scripts/train_gnn.py --tag gnn_s1 --layers 2 --epochs 150 --patience 20 --seed 1
python scripts/train_gnn.py --tag gnn_s2 --layers 2 --epochs 150 --patience 20 --seed 2
```

Generated flow XML is not committed. The two generator scripts are seeded and recreate it. Metrics are written to `reports/` and model weights to `artifacts/`. `notebooks/02_gnn_results.ipynb` builds the tables and charts above.

## Repository layout

```
src/flowsentinel/
  parser/        Mule XML -> graph and feature matrices
  injectors/     fault injectors, registry, plugin folder (custom/)
  models/        NumPy graph network, training data, metrics, prediction
  novelty.py     unseen-element report and connector-agnostic rules
scripts/         dataset generation and training
docs/            fault taxonomy
reports/         metrics from each run
notebooks/       analysis
```

## Results: code model and fusion

| Snippet-level / flow-level F1 | schema_mismatch | sfdc_unbounded_query |
|---|---|---|
| Rules | 1.000 / 1.000 | 1.000 / 1.000 |
| TF-IDF + logistic regression | 1.000 / 0.786 | 1.000 / 1.000 |
| Fine-tuned CodeBERT | 1.000 / 1.000 | 1.000 / 1.000 |

TF-IDF fails on unseen field names (flow-level recall 0.648); CodeBERT does not.

| System (3 seeds, test splits) | Macro-F1 | Any-fault precision | Any-fault recall | Any-fault F1 |
|---|---|---|---|---|
| Graph network only | 0.881 | 0.658 | 0.981 | 0.787 |
| Graph network + code model | 0.979 | 0.998 | 0.995 | 0.997 |

The faults are synthetic and rule-defined, so rules also solve the text faults perfectly. Scores on
real-world flows will be lower; the agent combines rules, models and retrieval.

## Agent

The agent reviews one Mule flow end to end: it analyses the flow, retrieves evidence, patches it, and a critic re-checks the patched flow before anything is reported.

```mermaid
flowchart LR
  A["Analyze<br/>graph network + CodeBERT + rules"] --> B["Retrieve<br/>incident knowledge base"]
  B --> C["Fix<br/>deterministic patchers"]
  C --> D["Verify<br/>critic: models + rules"]
  D -->|faults remain and are fixable| B
  D -->|done or stuck| E[Report]
  A -->|nothing found| E
```

| Step | What it does |
|---|---|
| Analyze | Scores the flow with the NumPy graph network, the fine-tuned CodeBERT (text faults) and independent rule detectors. A fault counts if either the models or the rules flag it. |
| Retrieve | Hybrid search (BM25 + dense embeddings, reciprocal rank fusion) over the incident knowledge base returns the cause, recommended fix, prevention and similar past incidents. |
| Fix | One deterministic patcher per fault, the inverse of the matching fault injector. Patches are reproducible and need no API key. |
| Verify | The critic re-analyses the patched flow with the models and the rules. The loop runs at most 3 rounds; a fault that cannot be fixed automatically is marked "needs human review". |
| Report | A Markdown and JSON report, plus the patched flow. |

No LLM is required. Detection, retrieval, fixing and verification are local, and the agent is "agentic" in the sense of a tool-using loop with a critic and a stopping rule. The short summary at the top of each report comes from a template by default; a local Ollama model (`FLOWSENTINEL_OLLAMA_MODEL`) or the Anthropic API (`ANTHROPIC_API_KEY`) can write it instead.

### Example

Input: `flow103_v004.xml`, which has two injected faults.

```
Status: fixed | Risk score: 1.0 | Fix rounds: 1

## missing_error_handler
- Found by: both (model probability 1.0)
- Why it matters: The flow has no error handler, so errors propagate unhandled to the caller or the runtime.
- Recommended fix: Add an error handler that logs the error with the correlation id and returns a clean error response.
- Applied: flow flow103: added an error handler that logs and propagates

## sfdc_unbounded_query
- Found by: both (model probability 0.998), at flow103
- Recommended fix: Add a LIMIT or filter, paginate large reads and use batch processing for bulk data.
- Applied: flow103: added LIMIT 1000 to the SOQL query

## Verification (critic: models + rules)
- Round 1: resolved ['missing_error_handler', 'sfdc_unbounded_query'], introduced none, still flagged none
```

### Evaluation

150 faulty and 50 clean flows from the held-out test split (seed 0), which the graph network never trained on. `python scripts/eval_agent.py` reproduces it.

| Check | Result |
|---|---|
| Injected faults detected | 1.000 |
| Injected faults cleared (models and rules both agree) | 1.000 |
| Flow fully clean after fixing | 1.000 |
| New faults introduced by a fix | 0.000 |
| Clean flows left untouched | 1.000 (50 flows) |

Every fault type scored 1.0 (`reports/agent_eval_per_fault.csv`), but some have very few flows (`scatter_gather_no_timeout` 1, `batch_unlimited_failures` 2, `sftp_no_host_verification` 3), so those rows are anecdotal.

### How to read these numbers

- "Detected" means the models or the rules flagged the fault. The rule detectors are exact on synthetic faults, so this column says little about the models; their stand-alone accuracy is in the fusion table above.
- The critic's two checks and the fixers were written from the same definition of each fault, so the 1.0s show the loop is self-consistent, not that it would score 1.0 on real flows.
- Faults are injected by rules into generated flows. Real flows are messier, so expect lower scores and treat every patch as a suggestion: always review the diff before merging.
- Faults outside the 18 known types get no automatic fix. They fall back to generic rule findings, the novelty check (elements never seen in training) and retrieval over the knowledge base.
## Results: retrieval (72 documents, 54 held-out symptom queries)

| Mode | Recall@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| BM25 (NumPy) | 0.778 | 0.963 | 0.981 | 0.874 |
| Dense (MiniLM) | 0.796 | 0.907 | 0.963 | 0.866 |
| Hybrid (RRF) | 0.778 | 0.981 | 1.000 | 0.875 |

The knowledge base is synthetic and the evaluation small, so this is a sanity check, not a benchmark.

## Run it

```
# API (interactive docs at http://localhost:8000/docs)
uvicorn flowsentinel.api:app --port 8000

# Web UI
streamlit run app/streamlit_app.py
```

| Endpoint | Purpose |
|---|---|
| `GET /health` | Is the service up |
| `POST /analyze` | Find faults (models + rules); changes nothing |
| `POST /review` | Full agent run: find, retrieve evidence, fix, verify; returns report, diff and patched XML |
| `POST /ask` | Search the incident knowledge base with a plain-language symptom |

The API has no authentication or rate limiting. Run it locally or on a private network and do not expose it publicly as is. Uploaded XML with `DOCTYPE` or `ENTITY` declarations is rejected.
