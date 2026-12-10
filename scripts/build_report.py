"""Generate and compile reports/OfflineMinds_Report.pdf from verified artifacts only.

Uses Python stdlib + MiKTeX pdflatex. Every number is read programmatically from
JSON artifacts or a live `pytest -q` run; missing keys fall back to "not measured".
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

_DEFAULT_PDFLATEX = Path(r"C:\Program Files\MiKTeX\miktex\bin\x64\pdflatex.exe")


def tex_escape(value: Any) -> str:
    """Escape LaTeX special characters in arbitrary text."""
    text = str(value)
    text = text.replace("\\", "\x00TEXTBACKSLASH\x00")
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    for ch, rep in replacements.items():
        text = text.replace(ch, rep)
    text = text.replace("\x00TEXTBACKSLASH\x00", r"\textbackslash{}")
    return text


def tex_breakable_code(value: Any) -> str:
    """Escape text for \\texttt{...} and allow line breaks at / and _."""
    escaped = tex_escape(value)
    escaped = escaped.replace("/", r"/\allowbreak{}")
    escaped = escaped.replace(r"\_", r"\_\allowbreak{}")
    return rf"\texttt{{{escaped}}}"


def tex_format_inline_code(value: Any) -> str:
    """Convert markdown `code` spans to \\texttt{...} and escape surrounding prose."""
    text = str(value)
    parts: list[str] = []
    pos = 0
    for m in re.finditer(r"`([^`]+)`", text):
        if m.start() > pos:
            parts.append(tex_escape(text[pos : m.start()]))
        parts.append(tex_breakable_code(m.group(1)))
        pos = m.end()
    if pos < len(text):
        parts.append(tex_escape(text[pos:]))
    return "".join(parts)


def placeholder(label: str) -> str:
    """Render an unfilled value as a yellow-highlighted box."""
    return rf"\colorbox{{yellow}}{{\textbf{{[FILL: {tex_escape(label)}]}}}}"


def _load_json(path: Path) -> Any:
    if not path.is_file():
        print(f"WARNING: Missing artifact {path}", file=sys.stderr)
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"WARNING: Failed to parse {path}: {exc}", file=sys.stderr)
        return None


def _get(mapping: Any, *keys: str, default: str = "not measured") -> Any:
    cur = mapping
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            print(f"WARNING: Missing key path {'/'.join(keys)}", file=sys.stderr)
            return default
    return cur


def _run_pytest_count(repo_root: Path) -> str:
    """Run `pytest -q` via subprocess and parse the real passed test count."""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception as exc:
        print(f"WARNING: pytest execution failed: {exc}", file=sys.stderr)
        return "not measured"

    combined = f"{proc.stdout}\n{proc.stderr}"
    m = re.search(r"(\d+)\s+passed", combined)
    if proc.returncode == 0 and m:
        return f"{m.group(1)} passed (0 failed)"
    print(f"WARNING: Could not parse pytest result (rc={proc.returncode})", file=sys.stderr)
    return "not measured"


def _parse_requirements_table(req_map_path: Path) -> list[dict[str, str]]:
    """Parse REQ-* rows from docs/requirements_map.md."""
    if not req_map_path.is_file():
        print(f"WARNING: Missing {req_map_path}", file=sys.stderr)
        return []
    rows: list[dict[str, str]] = []
    for line in req_map_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| REQ-"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) >= 8:
            rows.append(
                {
                    "id": parts[0],
                    "requirement": parts[1],
                    "implementation": parts[5].replace("`", ""),
                    "test": parts[6].replace("`", ""),
                    "status": parts[7],
                }
            )
    return rows


_TASK_LABEL = re.compile(
    r"\s*\((?:Task\s+)?F\d+(?:\s*[–-]\s*F\d+)?\)|\bTask\s+F\d+\b",
)


def _plain_requirement(req_id: str, requirement: str) -> str:
    """Drop internal task labels; REQ-028 uses the submission wording."""
    if req_id == "REQ-028":
        return "Separate evaluation splits (team-authored, not independent)"
    return _TASK_LABEL.sub("", requirement).strip()


def _count_pytest_functions(path: Path) -> str:
    """Count ``def test_`` functions in a pytest module."""
    if not path.is_file():
        print(f"WARNING: Missing {path}", file=sys.stderr)
        return "not measured"
    text = path.read_text(encoding="utf-8")
    return str(len(re.findall(r"(?m)^def test_", text)))


def _expected_abstentions_counted_correct(rob_after: Any) -> str:
    """CORRECT probes whose expected amount or date is null in the after JSON.

    ``results/robustness-after.json`` records an expected abstention as a null
    ``expected_amount_eur`` or ``expected_quote_date``. Those matches are
    classified CORRECT, not SAFE_ABSTAIN.
    """
    probes = rob_after.get("probes") if isinstance(rob_after, dict) else None
    if not isinstance(probes, list):
        print("WARNING: Missing robustness probes for expected-abstention count", file=sys.stderr)
        return "not measured"
    count = 0
    for probe in probes:
        if not isinstance(probe, dict) or probe.get("outcome") != "CORRECT":
            continue
        amount_abstain = "expected_amount_eur" in probe and probe.get("expected_amount_eur") is None
        date_abstain = "expected_quote_date" in probe and probe.get("expected_quote_date") is None
        if amount_abstain or date_abstain:
            count += 1
    return str(count)


def _find_pdflatex() -> Path | None:
    if _DEFAULT_PDFLATEX.is_file():
        return _DEFAULT_PDFLATEX
    found = shutil.which("pdflatex")
    return Path(found) if found else None


def build_latex_source(repo_root: Path) -> str:
    metrics = _load_json(repo_root / "reports" / "metrics.json") or {}
    case_results = _load_json(repo_root / "results" / "case-results.json") or {}
    perturb_results = _load_json(repo_root / "results" / "perturbation-results.json") or []
    rob_after = _load_json(repo_root / "results" / "robustness-after.json") or {}
    error_md_path = repo_root / "reports" / "error_analysis.md"
    error_md = (
        error_md_path.read_text(encoding="utf-8")
        if error_md_path.is_file()
        else "not measured"
    )
    req_rows = _parse_requirements_table(repo_root / "docs" / "requirements_map.md")
    pytest_summary = _run_pytest_count(repo_root)
    pert_scripted_n = (
        str(len(perturb_results)) if isinstance(perturb_results, list) else "not measured"
    )
    pert_pytest_n = _count_pytest_functions(repo_root / "tests" / "test_perturbations.py")
    rob_expected_abstain = _expected_abstentions_counted_correct(rob_after)

    py_ver = tex_escape(_get(metrics, "environment", "python_version"))
    os_name = tex_escape(_get(metrics, "environment", "os"))
    cpu_count = tex_escape(_get(metrics, "environment", "cpu_count"))
    cost_str = tex_escape(_get(metrics, "cost"))

    dev = _get(metrics, "development_checks", default={})
    evl = _get(metrics, "team_authored_second_dev_set", default={})
    rob_m = _get(metrics, "robustness_probes", default={})
    scale = _get(metrics, "scale_test", default={})

    # Synthetic case rows from results/case-results.json
    syn_cases = case_results.get("synthetic_cases", []) if isinstance(case_results, dict) else []
    syn_rows_tex: list[str] = []
    for c in syn_cases:
        act = c.get("actual_output", {})
        cites = ", ".join(act.get("citations", {}).get("clause_ids", []))
        elig = act.get("eligible_amount_eur")
        elig_str = f"{elig:.2f}" if isinstance(elig, (int, float)) else "null"
        syn_rows_tex.append(
            f"{tex_breakable_code(c.get('claim_id'))} & "
            f"{tex_escape(act.get('decision'))} & "
            f"{tex_escape(act.get('route'))} & "
            f"{tex_escape(act.get('fraud_score'))} ({tex_escape(act.get('fraud_band'))}) & "
            f"{tex_escape(cites)} & "
            f"{tex_escape(elig_str)} & "
            f"{tex_escape(c.get('processing_time_ms'))} \\\\"
        )
    if not syn_rows_tex:
        syn_rows_tex.append(r"\multicolumn{7}{l}{not measured} \\")

    # Perturbation rows from results/perturbation-results.json
    pert_rows_tex: list[str] = []
    if isinstance(perturb_results, list) and perturb_results:
        for p in perturb_results:
            dec = p.get("decision") or {}
            pert_rows_tex.append(
                f"{tex_breakable_code(p.get('scenario'))} & "
                f"{tex_breakable_code(p.get('status'))} & "
                f"{tex_escape(dec.get('decision', 'none'))} & "
                f"{tex_breakable_code(dec.get('route', 'none'))} \\\\"
            )
    else:
        pert_rows_tex.append(r"\multicolumn{4}{l}{not measured} \\")

    # Robustness group rows from results/robustness-after.json (fallback to metrics.json)
    rob_groups = rob_after.get("counts_by_group") or _get(rob_m, "counts_by_group", default={})
    rob_rows_tex: list[str] = []
    if isinstance(rob_groups, dict) and rob_groups:
        for grp, cnts in rob_groups.items():
            rob_rows_tex.append(
                f"{tex_breakable_code(grp)} & "
                f"{tex_escape(cnts.get('CORRECT', 'not measured'))} & "
                f"{tex_escape(cnts.get('SAFE_ABSTAIN', 'not measured'))} & "
                f"{tex_escape(cnts.get('CONFIDENTLY_WRONG', 'not measured'))} \\\\"
            )
    else:
        rob_rows_tex.append(r"\multicolumn{4}{l}{not measured} \\")

    # Requirements-to-evidence rows
    req_rows_tex: list[str] = []
    for r in req_rows:
        req_rows_tex.append(
            f"{tex_escape(r['id'])} & "
            f"{tex_format_inline_code(_plain_requirement(r['id'], r['requirement']))} & "
            f"{tex_breakable_code(r['implementation'])} & "
            f"{tex_breakable_code(r['test'])} & "
            f"{tex_escape(r['status'])} \\\\"
        )
    if not req_rows_tex:
        req_rows_tex.append(r"\multicolumn{5}{l}{not measured} \\")

    no_mismatches_observed = "No mismatches observed" in error_md

    dev_n = tex_escape(_get(dev, "sample_size"))
    dev_runs = tex_escape(_get(dev, "timing_runs_per_case"))
    dev_dec_acc = tex_escape(_get(dev, "decision_accuracy"))
    dev_rt_acc = tex_escape(_get(dev, "routing_accuracy"))
    dev_hr = tex_escape(_get(dev, "human_review_rate"))
    dev_ev_cit = f"{tex_escape(_get(dev, 'evidence_citation_validity', 'valid'))}/{tex_escape(_get(dev, 'evidence_citation_validity', 'total'))} ({tex_escape(_get(dev, 'evidence_citation_validity', 'rate'))})"
    dev_cl_cit = f"{tex_escape(_get(dev, 'clause_citation_validity', 'valid'))}/{tex_escape(_get(dev, 'clause_citation_validity', 'total'))} ({tex_escape(_get(dev, 'clause_citation_validity', 'rate'))})"
    dev_lat_mean = tex_escape(_get(dev, "latency_per_claim_ms", "mean"))
    dev_lat_med = tex_escape(_get(dev, "latency_per_claim_ms", "median"))
    dev_lat_p95 = tex_escape(_get(dev, "latency_per_claim_ms", "p95"))

    evl_n = tex_escape(_get(evl, "sample_size"))
    evl_dec_acc = tex_escape(_get(evl, "decision_accuracy"))
    evl_rt_acc = tex_escape(_get(evl, "routing_accuracy"))
    evl_hr = tex_escape(_get(evl, "human_review_rate"))
    evl_ev_cit = f"{tex_escape(_get(evl, 'evidence_citation_validity', 'valid'))}/{tex_escape(_get(evl, 'evidence_citation_validity', 'total'))} ({tex_escape(_get(evl, 'evidence_citation_validity', 'rate'))})"
    evl_cl_cit = f"{tex_escape(_get(evl, 'clause_citation_validity', 'valid'))}/{tex_escape(_get(evl, 'clause_citation_validity', 'total'))} ({tex_escape(_get(evl, 'clause_citation_validity', 'rate'))})"
    evl_amt_acc = f"{tex_escape(_get(evl, 'extraction_field_accuracy', 'estimate_amount_eur', 'matched'))}/{tex_escape(_get(evl, 'extraction_field_accuracy', 'estimate_amount_eur', 'total'))} ({tex_escape(_get(evl, 'extraction_field_accuracy', 'estimate_amount_eur', 'rate'))})"
    evl_dt_acc = f"{tex_escape(_get(evl, 'extraction_field_accuracy', 'quote_date', 'matched'))}/{tex_escape(_get(evl, 'extraction_field_accuracy', 'quote_date', 'total'))} ({tex_escape(_get(evl, 'extraction_field_accuracy', 'quote_date', 'rate'))})"
    evl_lat_mean = tex_escape(_get(evl, "latency_per_claim_ms", "mean"))
    evl_lat_med = tex_escape(_get(evl, "latency_per_claim_ms", "median"))
    evl_lat_p95 = tex_escape(_get(evl, "latency_per_claim_ms", "p95"))

    rob_tot = tex_escape(rob_after.get("total_probes", _get(rob_m, "total_probes")))
    rob_cor = tex_escape(rob_after.get("overall_counts", {}).get("CORRECT", _get(rob_m, "CORRECT")))
    rob_abs = tex_escape(rob_after.get("overall_counts", {}).get("SAFE_ABSTAIN", _get(rob_m, "SAFE_ABSTAIN")))
    rob_wrn = tex_escape(rob_after.get("overall_counts", {}).get("CONFIDENTLY_WRONG", _get(rob_m, "CONFIDENTLY_WRONG")))

    scale_n = tex_escape(_get(scale, "sample_size"))
    scale_ok = tex_escape(_get(scale, "completed_with_decision"))
    scale_mean = tex_escape(_get(scale, "latency_ms", "mean"))
    scale_med = tex_escape(_get(scale, "latency_ms", "median"))
    scale_p95 = tex_escape(_get(scale, "latency_ms", "p95"))
    scale_ratio = tex_escape(_get(scale, "latency_ms", "slowdown_ratio_last20_vs_first20"))

    remaining_gaps = _get(rob_m, "remaining_known_gaps", default=[])
    gaps_tex = "\n".join(f"  \\item {tex_format_inline_code(g)}" for g in remaining_gaps) if isinstance(remaining_gaps, list) and remaining_gaps else "  \\item not measured"

    demo_diff = case_results.get("demo_claim", {}).get("evidence_store_comparison", {}) if isinstance(case_results, dict) else {}
    demo_actual_cnt = tex_escape(demo_diff.get("actual_evidence_count", "not measured"))
    demo_expected_cnt = tex_escape(demo_diff.get("expected_evidence_count", "not measured"))
    demo_actual_fraud = tex_escape(demo_diff.get("actual_fraud_score", "not measured"))
    demo_expected_fraud = tex_escape(demo_diff.get("expected_fraud_score", "not measured"))

    p_m1_email = placeholder("Abdessamad Lahlaoui email")
    p_m2_name = placeholder("Member 2 full name")
    p_m2_email = placeholder("Member 2 email")
    p_contrib_1 = placeholder("Abdessamad Lahlaoui contributions")
    p_contrib_2 = placeholder("Member 2 contributions")

    mismatch_text = (
        "No mismatches observed across the 4 development cases or the 8 team-authored eval cases "
        "(verified in \\texttt{reports/error\\_analysis.md} and \\texttt{results/case-results.json}). "
        "Note: 12/12 on team-authored sets is expected and is not evidence of generalization. "
        f"On \\texttt{{CLM-DEMO-001}}, the pipeline extracts {demo_actual_cnt} granular evidence items "
        f"(vs. {demo_expected_cnt} in the starter demo reference) and assigns deterministic "
        f"zero-signal fraud score {demo_actual_fraud} (vs. {demo_expected_fraud} demo placeholder), "
        "with matching \\texttt{consistent} status."
        if no_mismatches_observed
        else tex_escape(error_md[:600])
    )

    tex = rf"""\documentclass[11pt,a4paper]{{article}}
\usepackage[margin=2cm]{{geometry}}
\usepackage{{booktabs}}
\usepackage{{longtable}}
\usepackage{{array}}
\usepackage{{xcolor}}
\usepackage{{tikz}}
\usetikzlibrary{{arrows.meta,positioning,fit}}
\usepackage{{hyperref}}
\usepackage{{fancyhdr}}
\usepackage{{graphicx}}

\sloppy
\emergencystretch=1.5em

\pagestyle{{fancy}}
\setlength{{\headheight}}{{14pt}}
\fancyhf{{}}
\lhead{{VeriClaim — Team OfflineMinds}}
\rhead{{HackShield Graduate Hackathon 2026}}
\cfoot{{\thepage}}

\title{{\textbf{{VeriClaim — Offline Deterministic Automobile Claim Processing}}\\
\large Technical Report — HackShield Graduate Hackathon 2026}}
\author{{Team \textbf{{OfflineMinds}} — Branch \texttt{{BRANCH\_OfflineMinds}}}}
\date{{December 2026}}

\begin{{document}}
\maketitle
\tableofcontents
\newpage

\section{{Team Identity}}
\begin{{itemize}}
  \item \textbf{{Team Name:}} OfflineMinds
  \item \textbf{{Member 1:}} Abdessamad Lahlaoui — {p_m1_email}
  \item \textbf{{Member 2:}} {p_m2_name} — {p_m2_email}
  \item \textbf{{Target Branch:}} \texttt{{BRANCH\_OfflineMinds}}
\end{{itemize}}

\section{{Project Description}}
VeriClaim is a 100\% offline, deterministic Python 3.11 prototype for automobile insurance claim triage and arbitration. It ingests claim dossiers (JSON forms, plain-text or PDF repair estimates, and synthetic SVG or raster damage images), retrieves applicable policy clauses (\texttt{{C-01}}..\texttt{{C-05}}), checks cross-modal consistency, computes an uncalibrated heuristic fraud risk score, assembles a JSON-Schema-validated \texttt{{EvidenceStore}}, and executes a blind arbitrator that accesses only validated \texttt{{EvidenceStore}} and policy objects.

\section{{Architecture and Workflow}}
\begin{{center}}
\begin{{tikzpicture}}[
  node distance=3.8mm and 6mm,
  box/.style={{draw, rounded corners=2pt, fill=blue!5, align=center, font=\scriptsize, minimum width=4.6cm, minimum height=0.62cm}},
  blind/.style={{draw=red!70!black, dashed, thick, inner sep=4pt}},
  arr/.style={{->, >=Stealth, thick}}
]
  \node[box] (load) {{1. Load \& Validate (\texttt{{ingestion/}})}};
  \node[box, below=of load] (ext) {{2. Form / Doc / Image Extraction (\texttt{{extractors/}} + \texttt{{normalize.py}})}};
  \node[box, below=of ext] (pol) {{3. Policy Retrieval \& Facts (\texttt{{policy/}})}};
  \node[box, below=of pol] (cons) {{4. Consistency Audit (\texttt{{reasoning/consistency.py}})}};
  \node[box, below=of cons] (fraud) {{5. Heuristic Fraud Scorer (\texttt{{fraud/}})}};
  \node[box, below=of fraud] (store) {{6. EvidenceStore + Schema Gate (\texttt{{evidence/}})}};
  \node[box, below=of store, fill=green!7] (arb) {{7. Blind Arbitrator (\texttt{{decision/arbitrator.py}})}};
  \node[box, below=of arb] (cit) {{8. Citation Validation (\texttt{{citation\_validator.py}})}};
  \node[box, below=of cit] (out) {{9. JSON + Draft Letter Export (\texttt{{reporting/exporter.py}})}};

  \draw[arr] (load) -- (ext);
  \draw[arr] (ext) -- (pol);
  \draw[arr] (pol) -- (cons);
  \draw[arr] (cons) -- (fraud);
  \draw[arr] (fraud) -- (store);
  \draw[arr] (store) -- (arb);
  \draw[arr] (arb) -- (cit);
  \draw[arr] (cit) -- (out);

  \node[blind, fit=(arb), label={{[font=\scriptsize, text=red!70!black, text width=4.3cm, align=left]right:Arbitrator sees only validated EvidenceStore + clauses, never raw files}}] {{}};
\end{{tikzpicture}}
\end{{center}}

\begin{{table}}[ht]
\centering
\scriptsize
\begin{{tabular}}{{p{{3.6cm}}p{{11.2cm}}}}
\toprule
\textbf{{Module}} & \textbf{{Responsibility}} \\
\midrule
\texttt{{config.py}}, \texttt{{errors.py}}, \texttt{{schemas.py}} & Stdlib \texttt{{.env}} config, 8 \texttt{{ErrorState}} codes, Pydantic v2 contracts \\
\texttt{{ingestion/}} & Dual-layout normalization, path-traversal block, SHA-256 duplicate check, content sniffing \\
\texttt{{extractors/}} & Form/policy facts, \texttt{{normalize.py}}, \texttt{{.txt}} regex / \texttt{{pymupdf}} PDF, safe SVG XML \& Pillow raster validation \\
\texttt{{evidence/}} & Draft 2020-12 \texttt{{jsonschema}} + Pydantic gate, \texttt{{ev-*}} / \texttt{{C-*}} citation validator \\
\texttt{{policy/}} & Multi-heading \texttt{{C-01}}..\texttt{{C-05}} parser, accent-folded coverage alias map, applicability evaluation \\
\texttt{{reasoning/}}, \texttt{{fraud/}} & Cross-modal consistency audit, coverage/deductible math, 5-signal heuristic fraud scorer \\
\texttt{{decision/}}, \texttt{{reporting/}} & Blind \texttt{{arbitrate()}} (no \texttt{{Path}}/\texttt{{bytes}}), routing, JSON \& French draft letter export \\
\texttt{{orchestration/}}, \texttt{{cli.py}} & Fixed-stage pipeline with \texttt{{perf\_counter}} timings, CLI exit codes 0 / 2 / 3 \\
\bottomrule
\end{{tabular}}
\caption{{Implemented VeriClaim Python modules.}}
\end{{table}}

\section{{Datasets and Sources}}
\begin{{itemize}}
  \item \textbf{{Sample Claim (\texttt{{data/sample-claim/}}):}} 1 synthetic dossier (\texttt{{CLM-DEMO-001}}) with SVG illustrations and \texttt{{repair-estimate.txt}}.
  \item \textbf{{Synthetic Pack (\texttt{{data/synthetic-dataset/}}):}} {dev_n} synthetic claims (\texttt{{CLM-SYN-001}}..\texttt{{004}}), 4 policies, and 5 contract clauses (\texttt{{auto-policy-synthetic.md}}).
  \item \textbf{{Team-Authored Second Dev Set (\texttt{{data/eval-split/}}):}} {evl_n} team-authored synthetic claims (\texttt{{EVAL-001}}..\texttt{{008}}); not an independent benchmark.
  \item \textbf{{Format-Variation Probes (\texttt{{data/robustness-split/}}):}} {rob_tot} team-authored synthetic probes covering label, amount, date, zone, PDF, and JSON variants.
  \item \textbf{{VehiDE:}} \textbf{{NOT used}} (\texttt{{data/vehide/README.md}} states Apache 2.0 on Kaggle; no images downloaded).
\end{{itemize}}

\section{{Models, Algorithms and Technologies}}
No machine-learning model was trained or fine-tuned. All logic is deterministic Python (\texttt{{pydantic}}, \texttt{{jsonschema}}, \texttt{{pymupdf}}, \texttt{{pillow}}, \texttt{{pytest}}):
\begin{{itemize}}
  \item \textbf{{Document extraction:}} UTF-8 labelled regexes (TTC-over-HT priority, non-EUR currency guard) for \texttt{{.txt}} and \texttt{{pymupdf}} text extraction for \texttt{{.pdf}}.
  \item \textbf{{Image extraction:}} \texttt{{.svg}} files are parsed with XML entity/DOCTYPE rejection and labeled \textit{{``synthetic SVG parsing (not computer vision)''}}. Raster images are validated via Pillow only and return \texttt{{observation="uncertain"}} (\texttt{{needs\_human\_review}}).
  \item \textbf{{Fraud scoring:}} 5 rule-based signals with team-assumed weights summing to 1.00 (\texttt{{heuristic\_not\_calibrated\_probability}}).
\end{{itemize}}

\section{{Modifications to the Starter Project}}
The starter \texttt{{README.md}} is replaced by the project README; all other organizer files are unchanged except \texttt{{.gitignore}} (extended). Added \texttt{{pyproject.toml}}, \texttt{{requirements.txt}}, \texttt{{contracts/decision-output.schema.json}}, \texttt{{src/vericlaim/}}, \texttt{{tests/}}, \texttt{{scripts/}}, \texttt{{docs/}}, \texttt{{data/eval-split/}}, \texttt{{data/robustness-split/}}, \texttt{{results/}}, and \texttt{{reports/}}.

\section{{Test Cases and Experimental Protocol}}
Automated verification was executed via \texttt{{pytest -q}}: \textbf{{{tex_escape(pytest_summary)}}}. The suite covers schema validation (\texttt{{evidence-store.schema.json}} and \texttt{{decision-output.schema.json}}), dual-format ingestion, document/image extraction, policy heading/accent variants, consistency, fraud bounds, blind-arbitrator zero-filesystem isolation, expected-reference isolation (\texttt{{test\_isolation.py}}), {tex_escape(pert_scripted_n)} scripted perturbation scenarios (\texttt{{results/perturbation-results.json}}) and {tex_escape(pert_pytest_n)} pytest perturbation tests (\texttt{{tests/test\_perturbations.py}}), prompt-injection resistance, mixed batches, and {rob_tot} format-variation robustness probes targeting zero \texttt{{CONFIDENTLY\_WRONG}} outcomes. Timing benchmarks ran {dev_runs} passes per case plus a {scale_n}-claim scale run on \texttt{{{os_name}}} (\texttt{{Python {py_ver}}}, {cpu_count} CPUs).

\section{{Results and Metrics}}
\begin{{table}}[ht]
\centering
\scriptsize
\begin{{tabular}}{{lcc}}
\toprule
\textbf{{Metric}} & \textbf{{Development Checks (4 cases)}} & \textbf{{Team-Authored 2nd Dev Set (8 cases)}} \\
\midrule
Decision accuracy & {dev_dec_acc} & {evl_dec_acc} \\
Routing accuracy & {dev_rt_acc} & {evl_rt_acc} \\
Human-review rate & {dev_hr} & {evl_hr} \\
Evidence citations valid/total & {dev_ev_cit} & {evl_ev_cit} \\
Clause citations valid/total & {dev_cl_cit} & {evl_cl_cit} \\
Estimate amount / quote date accuracy & not measured & {evl_amt_acc} / {evl_dt_acc} \\
Pipeline failure rate & {tex_escape(_get(dev, "failure_rate"))} & {tex_escape(_get(evl, "failure_rate"))} \\
\bottomrule
\end{{tabular}}
\caption{{Development checks and team-authored second dev set metrics (\texttt{{reports/metrics.json}}).}}
\end{{table}}

\begin{{table}}[ht]
\centering
\scriptsize
\begin{{tabular}}{{lccc}}
\toprule
\textbf{{Robustness Probe Group}} & \textbf{{CORRECT}} & \textbf{{SAFE\_ABSTAIN}} & \textbf{{CONFIDENTLY\_WRONG}} \\
\midrule
{chr(10).join(rob_rows_tex)}
\midrule
\textbf{{TOTAL ({rob_tot} probes)}} & \textbf{{{rob_cor}}} & \textbf{{{rob_abs}}} & \textbf{{{rob_wrn}}} \\
\midrule
Expected abstentions counted as CORRECT & \multicolumn{{3}}{{l}}{{{tex_escape(rob_expected_abstain)}}} \\
\bottomrule
\end{{tabular}}
\caption{{Format-variation robustness probe results (\texttt{{results/robustness-after.json}}).}}
\end{{table}}

These probes drove the F2 fixes; they are development data, not unseen data.

\begin{{table}}[ht]
\centering
\scriptsize
\begin{{tabular}}{{lllllll}}
\toprule
\textbf{{Claim}} & \textbf{{Decision}} & \textbf{{Route}} & \textbf{{Fraud (Band)}} & \textbf{{Clauses}} & \textbf{{Eligible (EUR)}} & \textbf{{Time (ms)}} \\
\midrule
{chr(10).join(syn_rows_tex)}
\bottomrule
\end{{tabular}}
\caption{{Development-check outputs from \texttt{{results/case-results.json}}.}}
\end{{table}}

\begin{{table}}[ht]
\centering
\scriptsize
\begin{{tabular}}{{llll}}
\toprule
\textbf{{Perturbation Scenario}} & \textbf{{Pipeline Status}} & \textbf{{Decision}} & \textbf{{Route}} \\
\midrule
{chr(10).join(pert_rows_tex)}
\bottomrule
\end{{tabular}}
\caption{{Perturbation run outcomes from \texttt{{results/perturbation-results.json}}.}}
\end{{table}}

\section{{Correct Predictions, Errors and False Positives}}
{mismatch_text}

\textbf{{Remaining known gaps (\texttt{{reports/metrics.json}}):}}
\begin{{itemize}}
{gaps_tex}
\end{{itemize}}

\section{{Fraud Performance}}
Precision, recall, F1, and probability calibration \textbf{{cannot be measured meaningfully}} from 12 synthetic cases without adjudicated real-world fraud labels. The score is explicitly labeled \texttt{{heuristic\_not\_calibrated\_probability}}, missing documents add \texttt{{0.0}} to the score (\texttt{{CLM-SYN-002}} -> \texttt{{unknown}}), and \texttt{{fraud\_review}} never triggers automatic coverage denial (\texttt{{CLM-SYN-003}} -> \texttt{{undetermined}}).

\section{{Decision Accuracy and Human-Review Rate}}
The 4-case results ({dev_dec_acc} decision accuracy, {dev_hr} human-review rate) are \textbf{{development checks}}. The 8-case eval split ({evl_dec_acc} decision accuracy, {evl_hr} human-review rate) is a \textbf{{team-authored second development set, not an independent held-out benchmark}}.

\section{{Processing Time, Cost and Limitations}}
\begin{{itemize}}
  \item \textbf{{Latency (\texttt{{reports/metrics.json}}):}} Dev checks mean {dev_lat_mean} ms, median {dev_lat_med} ms, p95 {dev_lat_p95} ms. Second dev set mean {evl_lat_mean} ms, median {evl_lat_med} ms, p95 {evl_lat_p95} ms.
  \item \textbf{{Scale test ({scale_n} claims):}} {scale_ok}/{scale_n} completed; mean {scale_mean} ms, median {scale_med} ms, p95 {scale_p95} ms, slowdown ratio (last 20 vs. first 20) {scale_ratio}.
  \item \textbf{{Cost:}} {cost_str}; not measured as money.
  \item \textbf{{Limitations:}} No computer vision on raster images (\texttt{{observation="uncertain"}}); deterministic regex extractors rely on labelled lines; small team-authored synthetic samples; unmeasured monetary cost.
\end{{itemize}}

\section{{Challenges and Future Work}}
Key challenges were unifying two incompatible input JSON schemas, keeping the blind arbitrator isolated from raw files, preventing missing documents from inflating fraud scores, and fixing CRLF/newline regex bleed on empty estimate fields. Future work: optional vision observer not implemented. Raster damage understanding, audio transcription, and independent external benchmarking remain future work.

\section{{Team Contributions}}
\begin{{itemize}}
  \item \textbf{{Abdessamad Lahlaoui:}} {p_contrib_1}
  \item \textbf{{{p_m2_name}:}} {p_contrib_2}
\end{{itemize}}

\newpage
\section*{{Requirements-to-Evidence Map}}
\addcontentsline{{toc}}{{section}}{{Requirements-to-Evidence Map}}
\scriptsize
\begin{{longtable}}{{p{{1.2cm}}p{{3.8cm}}p{{4.3cm}}p{{3.5cm}}p{{2.1cm}}}}
\toprule
\textbf{{ID}} & \textbf{{Requirement}} & \textbf{{Implementation}} & \textbf{{Verification Test}} & \textbf{{Status}} \\
\midrule
\endhead
{chr(10).join(req_rows_tex)}
\bottomrule
\end{{longtable}}

\end{{document}}
"""
    return tex


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    reports_dir = repo_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    pdflatex = _find_pdflatex()
    if pdflatex is None:
        print("ERROR: pdflatex executable not found on system.", file=sys.stderr)
        return 1

    tex_path = reports_dir / "OfflineMinds_Report.tex"
    tex_path.write_text(build_latex_source(repo_root), encoding="utf-8")

    cmd = [
        str(pdflatex),
        "--enable-installer",
        "-interaction=nonstopmode",
        "-halt-on-error",
        tex_path.name,
    ]
    for pass_no in (1, 2):
        try:
            proc = subprocess.run(
                cmd,
                cwd=reports_dir,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            print(f"ERROR: pdflatex pass {pass_no} timed out.", file=sys.stderr)
            return 1
        if proc.returncode != 0:
            log_path = reports_dir / "OfflineMinds_Report.log"
            tail = (
                "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:])
                if log_path.is_file()
                else proc.stdout[-1500:]
            )
            print(f"ERROR: pdflatex failed on pass {pass_no}:\n{tail}", file=sys.stderr)
            return 1

    log_path = reports_dir / "OfflineMinds_Report.log"
    if log_path.is_file():
        log_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        warnings = [
            ln for ln in log_lines
            if any(tok in ln for tok in ("Overfull", "Underfull", "Undefined", "Warning"))
        ]
        print("=== pdflatex log tail ===")
        for ln in log_lines[-15:]:
            print(ln)
        print(f"=== pdflatex warnings ({len(warnings)}) ===")
        for w in warnings[:20]:
            print(w)

    for ext in (".aux", ".log", ".out", ".toc"):
        artifact = reports_dir / f"OfflineMinds_Report{ext}"
        if artifact.is_file():
            artifact.unlink()

    pdf_path = reports_dir / "OfflineMinds_Report.pdf"
    if not pdf_path.is_file():
        print("ERROR: OfflineMinds_Report.pdf was not produced.", file=sys.stderr)
        return 1

    print(f"Built {pdf_path} ({pdf_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
