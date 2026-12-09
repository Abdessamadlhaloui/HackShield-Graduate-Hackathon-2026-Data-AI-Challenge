"""Deterministic JSON exporters and draft settlement/decision letter builder."""

from __future__ import annotations

import json
from pathlib import Path

from vericlaim.schemas import ClaimDecision, PipelineResult


def build_draft_letter(decision: ClaimDecision) -> str:
    """Generate a deterministic, citation-grounded draft decision letter."""
    ev_str = ", ".join(decision.citations.evidence_ids) or "aucune"
    cl_str = ", ".join(decision.citations.clause_ids) or "aucune"

    if decision.decision == "covered":
        amount_line = (
            f"Montant eligible retenu (apres deduction de la franchise) : {decision.eligible_amount_eur:.2f} EUR."
            if decision.eligible_amount_eur is not None
            else ""
        )
        return (
            f"Objet : Decision de prise en charge — Dossier {decision.claim_id}\n\n"
            f"Bonjour,\n\n"
            f"Apres examen des pieces du dossier {decision.claim_id}, votre sinistre est couvert.\n"
            f"{amount_line}\n"
            f"Clauses contractuelles appliquees : {cl_str}.\n"
            f"References de preuves : {ev_str}.\n\n"
            f"Cordialement,\nVeriClaim Mutual (Prototype)"
        )

    if decision.decision == "not_covered":
        return (
            f"Objet : Decision de non-garantie — Dossier {decision.claim_id}\n\n"
            f"Bonjour,\n\n"
            f"Apres examen des pieces du dossier {decision.claim_id}, la garantie demandee ne s'applique pas.\n"
            f"Motif : {decision.explanation}\n"
            f"Clauses contractuelles citees : {cl_str}.\n"
            f"References de preuves : {ev_str}.\n\n"
            f"Cordialement,\nVeriClaim Mutual (Prototype)"
        )

    missing_txt = (
        f"Elements manquants ou a verifier : {'; '.join(decision.missing_information)}.\n"
        if decision.missing_information
        else ""
    )
    return (
        f"Objet : Mise en revue humaine ({decision.route}) — Dossier {decision.claim_id}\n\n"
        f"Bonjour,\n\n"
        f"Votre dossier {decision.claim_id} necessite un examen complementaire par un gestionnaire ({decision.route}).\n"
        f"{missing_txt}"
        f"Clauses contractuelles associees : {cl_str}.\n"
        f"References de preuves : {ev_str}.\n\n"
        f"Cordialement,\nVeriClaim Mutual (Prototype)"
    )


def export_decision_json(decision: ClaimDecision, output_path: Path) -> Path:
    """Write a single ClaimDecision to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(decision.model_dump(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path


def export_pipeline_results_json(results: list[PipelineResult], output_path: Path) -> Path:
    """Write a list of PipelineResult objects to JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [res.model_dump() for res in results]
    output_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path
