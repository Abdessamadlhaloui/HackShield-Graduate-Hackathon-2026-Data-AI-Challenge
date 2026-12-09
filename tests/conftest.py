"""Shared pytest fixtures providing repository-root and dataset paths."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def repo_root() -> Path:
    """Return the HackShield repository root directory."""
    return Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def contracts_dir(repo_root: Path) -> Path:
    """Return the contracts directory."""
    return repo_root / "contracts"


@pytest.fixture(scope="session")
def evidence_store_schema_path(contracts_dir: Path) -> Path:
    """Return the EvidenceStore JSON schema path."""
    return contracts_dir / "evidence-store.schema.json"


@pytest.fixture(scope="session")
def sample_claim_dir(repo_root: Path) -> Path:
    """Return the data/sample-claim directory."""
    return repo_root / "data" / "sample-claim"


@pytest.fixture(scope="session")
def synthetic_dataset_dir(repo_root: Path) -> Path:
    """Return the data/synthetic-dataset directory."""
    return repo_root / "data" / "synthetic-dataset"
