from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import sqlite3
from threading import Barrier
from uuid import UUID, uuid4

import pandas as pd
import pytest

from bh_doc_validator.config import ValidationConfig
from bh_doc_validator.exceptions import (
    PersistenceError,
    ReviewNotRequiredError,
    RunNotFoundError,
    ValidationResultNotFoundError,
)
from bh_doc_validator.io import load_appointments, load_documentation
from bh_doc_validator.persistence import (
    SCHEMA_VERSION,
    RunRecord,
    SQLiteRunRepository,
)
from bh_doc_validator.service import ValidationRunService, validate_batch


def sample_batch(project_root: Path):
    appointments = load_appointments(project_root / "data/sample/appointments.csv")
    documentation = load_documentation(project_root / "data/sample/documentation.csv")
    config = ValidationConfig.from_file(project_root / "config/validation_rules.json")
    return appointments, documentation, validate_batch(appointments, documentation, config)


def make_run(batch, **overrides) -> RunRecord:
    values = {
        "run_id": str(uuid4()),
        "created_at": "2026-08-16T12:00:00.000000Z",
        "source": "pytest",
        "rules_version": batch.rules_version,
        "rules_fingerprint": batch.rules_fingerprint,
        "appointment_count": batch.appointment_count,
        "documentation_count": batch.documentation_count,
        "result_count": batch.result_count,
        "valid_count": batch.valid_count,
        "exception_count": batch.exception_count,
        "review_count": batch.review_count,
    }
    values.update(overrides)
    return RunRecord(**values)


def persisted_records(frame: pd.DataFrame) -> list[dict[str, object]]:
    return [
        {"result_order": result_order, **record}
        for result_order, record in enumerate(frame.to_dict(orient="records"))
    ]


def test_database_initialization_is_idempotent(tmp_path: Path) -> None:
    database_path = tmp_path / "validator.sqlite3"
    repository = SQLiteRunRepository(database_path)

    repository.initialize()
    repository.initialize()

    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert version == SCHEMA_VERSION
    assert {
        "validation_runs",
        "validation_results",
        "review_dispositions",
    }.issubset(tables)


def test_v1_database_migrates_without_losing_run_or_results(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    database_path = tmp_path / "migration.sqlite3"
    repository = SQLiteRunRepository(database_path)
    repository.initialize()
    repository.save_run(run, batch.detailed)

    with sqlite3.connect(database_path) as connection:
        connection.execute("DROP TABLE review_dispositions")
        connection.execute("DROP INDEX idx_validation_runs_idempotency_key")
        connection.execute(
            "ALTER TABLE validation_runs DROP COLUMN rules_fingerprint"
        )
        connection.execute(
            "ALTER TABLE validation_runs DROP COLUMN request_fingerprint"
        )
        connection.execute("ALTER TABLE validation_runs DROP COLUMN idempotency_key")
        connection.execute("PRAGMA user_version = 1")

    migrated = SQLiteRunRepository(database_path)
    migrated.initialize()
    result_total, results = migrated.get_results(run.run_id, limit=100, offset=0)

    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(validation_runs)")
        }
        stored_metadata = connection.execute(
            "SELECT idempotency_key, request_fingerprint, rules_fingerprint "
            "FROM validation_runs"
        ).fetchone()

    assert version == SCHEMA_VERSION
    assert {
        "idempotency_key",
        "request_fingerprint",
        "rules_fingerprint",
    }.issubset(columns)
    assert migrated.get_run(run.run_id) == replace(run, rules_fingerprint=None)
    assert result_total == batch.result_count
    assert results == persisted_records(batch.detailed)
    assert stored_metadata == (None, None, None)


def test_v2_database_migrates_with_null_legacy_rules_fingerprint(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    database_path = tmp_path / "v2-migration.sqlite3"
    repository = SQLiteRunRepository(database_path)
    repository.initialize()
    repository.save_run(run, batch.detailed)

    with sqlite3.connect(database_path) as connection:
        connection.execute("DROP TABLE review_dispositions")
        connection.execute("ALTER TABLE validation_runs DROP COLUMN rules_fingerprint")
        connection.execute("PRAGMA user_version = 2")

    migrated = SQLiteRunRepository(database_path)
    migrated.initialize()
    new_run = make_run(batch)
    migrated.save_run(new_run, batch.detailed)

    assert migrated.get_run(run.run_id) == replace(run, rules_fingerprint=None)
    assert migrated.get_run(new_run.run_id) == new_run
    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        legacy_fingerprint = connection.execute(
            "SELECT rules_fingerprint FROM validation_runs WHERE run_id = ?",
            (run.run_id,),
        ).fetchone()[0]
        new_fingerprint = connection.execute(
            "SELECT rules_fingerprint FROM validation_runs WHERE run_id = ?",
            (new_run.run_id,),
        ).fetchone()[0]
    assert version == SCHEMA_VERSION
    assert legacy_fingerprint is None
    assert new_fingerprint == new_run.rules_fingerprint


def test_v3_database_migrates_to_review_dispositions(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    database_path = tmp_path / "v3-migration.sqlite3"
    repository = SQLiteRunRepository(database_path)
    repository.initialize()
    repository.save_run(run, batch.detailed)

    with sqlite3.connect(database_path) as connection:
        connection.execute("DROP TABLE review_dispositions")
        connection.execute("PRAGMA user_version = 3")

    migrated = SQLiteRunRepository(database_path)
    migrated.initialize()

    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' "
            "AND name = 'review_dispositions'"
        ).fetchone()
    assert version == SCHEMA_VERSION
    assert table == ("review_dispositions",)
    assert migrated.get_run(run.run_id) == run


def test_sample_run_round_trips_and_exceptions_are_filtered(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    database_path = tmp_path / "validator.sqlite3"
    repository = SQLiteRunRepository(database_path)
    repository.initialize()

    repository.save_run(run, batch.detailed)

    reopened = SQLiteRunRepository(database_path)
    stored_run = reopened.get_run(run.run_id)
    result_total, results = reopened.get_results(
        run.run_id, limit=100, offset=0
    )
    exception_total, exceptions = reopened.get_results(
        run.run_id, limit=100, offset=0, exceptions_only=True
    )

    assert stored_run == run
    assert result_total == 13
    assert exception_total == 8
    assert results == persisted_records(batch.detailed)
    assert exceptions == [
        record for record in persisted_records(batch.detailed) if record["is_exception"]
    ]
    assert all(record["is_exception"] is True for record in exceptions)


def test_service_persists_effective_rules_fingerprint(
    tmp_path: Path, project_root: Path
) -> None:
    appointments, documentation, batch = sample_batch(project_root)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    service = ValidationRunService(
        repository, project_root / "config/validation_rules.json"
    )

    run = service.create_run(appointments, documentation, source="fingerprint-test")

    assert run.rules_fingerprint == batch.rules_fingerprint
    assert repository.get_run(run.run_id).rules_fingerprint == batch.rules_fingerprint
    with sqlite3.connect(repository.database_path) as connection:
        stored_fingerprint = connection.execute(
            "SELECT rules_fingerprint FROM validation_runs WHERE run_id = ?",
            (run.run_id,),
        ).fetchone()[0]
    assert stored_fingerprint == batch.rules_fingerprint


def test_review_dispositions_are_append_only_and_preserve_result(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    repository.save_run(run, batch.detailed)
    _, before_results = repository.get_results(run.run_id, limit=100, offset=0)
    review_result = next(item for item in before_results if item["requires_review"])
    result_order = review_result["result_order"]

    first = repository.create_review_disposition(
        run_id=run.run_id,
        result_order=result_order,
        decision_type="follow_up_requested",
        reviewer_alias="reviewer-a",
        rationale="Confirm the provider assignment before operational follow-up.",
        follow_up_status="open",
    )
    second = repository.create_review_disposition(
        run_id=run.run_id,
        result_order=result_order,
        decision_type="escalated",
        reviewer_alias="reviewer-b",
        rationale="Escalated after the provider assignment remained unclear.",
        follow_up_status="open",
    )
    reopened = SQLiteRunRepository(repository.database_path)
    history = reopened.list_review_dispositions(
        run_id=run.run_id, result_order=result_order
    )
    _, after_results = reopened.get_results(run.run_id, limit=100, offset=0)

    assert [item.disposition_id for item in history] == [
        first.disposition_id,
        second.disposition_id,
    ]
    assert first.disposition_id != second.disposition_id
    assert UUID(first.disposition_id)
    assert datetime.fromisoformat(first.created_at.replace("Z", "+00:00")).tzinfo
    assert after_results == before_results


def test_review_disposition_rejects_missing_nonreview_and_unknown_results(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    repository.save_run(run, batch.detailed)
    _, results = repository.get_results(run.run_id, limit=100, offset=0)
    nonreview_order = next(
        item["result_order"] for item in results if not item["requires_review"]
    )
    kwargs = {
        "decision_type": "acknowledged",
        "reviewer_alias": "reviewer-a",
        "rationale": "Reviewed the persisted evidence.",
        "follow_up_status": "not_required",
    }

    with pytest.raises(ReviewNotRequiredError):
        repository.create_review_disposition(
            run_id=run.run_id, result_order=nonreview_order, **kwargs
        )
    with pytest.raises(ValidationResultNotFoundError):
        repository.create_review_disposition(
            run_id=run.run_id, result_order=999, **kwargs
        )
    with pytest.raises(RunNotFoundError):
        repository.create_review_disposition(
            run_id=str(uuid4()), result_order=0, **kwargs
        )


@pytest.mark.parametrize(
    ("decision_type", "follow_up_status"),
    [("not_a_decision", "open"), ("acknowledged", "not_a_status")],
)
def test_review_disposition_database_constraints_reject_invalid_values(
    tmp_path: Path,
    project_root: Path,
    decision_type: str,
    follow_up_status: str,
) -> None:
    _, _, batch = sample_batch(project_root)
    run = make_run(batch)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    repository.save_run(run, batch.detailed)
    _, results = repository.get_results(run.run_id, limit=100, offset=0)
    result_order = next(item["result_order"] for item in results if item["requires_review"])

    with pytest.raises(PersistenceError, match="review disposition"):
        repository.create_review_disposition(
            run_id=run.run_id,
            result_order=result_order,
            decision_type=decision_type,
            reviewer_alias="reviewer-a",
            rationale="Checked the case.",
            follow_up_status=follow_up_status,
        )


@pytest.mark.parametrize(
    "rules_fingerprint",
    [None, "a" * 63, "g" * 64],
)
def test_repository_rejects_missing_or_malformed_rules_fingerprint(
    tmp_path: Path,
    project_root: Path,
    rules_fingerprint: str | None,
) -> None:
    _, _, batch = sample_batch(project_root)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()

    with pytest.raises(PersistenceError, match="SHA-256 hexadecimal"):
        repository.save_run(
            make_run(batch, rules_fingerprint=rules_fingerprint),
            batch.detailed,
        )

    assert repository.count_runs() == 0


def test_service_generates_unique_uuid_runs_and_newest_first_history(
    tmp_path: Path, project_root: Path
) -> None:
    appointments, documentation, _ = sample_batch(project_root)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    service = ValidationRunService(
        repository, project_root / "config/validation_rules.json"
    )

    first = service.create_run(appointments, documentation, source="first")
    second = service.create_run(appointments, documentation, source="second")
    total, history = repository.list_runs(limit=10, offset=0)

    assert UUID(first.run_id) != UUID(second.run_id)
    assert total == 2
    assert [run.run_id for run in history] == [second.run_id, first.run_id]
    assert all(datetime.fromisoformat(run.created_at.replace("Z", "+00:00")).tzinfo for run in history)


def test_persistence_transaction_rolls_back_partial_run(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    run = make_run(batch)
    invalid_results = batch.detailed.copy()
    invalid_results["matched_note_count"] = invalid_results[
        "matched_note_count"
    ].astype(object)
    invalid_results.loc[0, "matched_note_count"] = "not-an-integer"

    with pytest.raises(PersistenceError, match="Could not persist"):
        repository.save_run(run, invalid_results)

    assert repository.count_runs() == 0
    with pytest.raises(RunNotFoundError):
        repository.get_run(run.run_id)


def test_concurrent_idempotent_writes_create_one_complete_run(
    tmp_path: Path, project_root: Path
) -> None:
    _, _, batch = sample_batch(project_root)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    candidates = [make_run(batch), make_run(batch)]
    barrier = Barrier(2)

    def save(candidate: RunRecord) -> tuple[RunRecord, bool]:
        barrier.wait()
        return repository.save_run_idempotently(
            candidate,
            batch.detailed,
            idempotency_key="n8n-concurrent-retry",
            request_fingerprint="a" * 64,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(save, candidates))

    stored_ids = {outcome[0].run_id for outcome in outcomes}
    replay_flags = {outcome[1] for outcome in outcomes}
    stored_run = repository.get_run(next(iter(stored_ids)))
    result_total, _ = repository.get_results(
        stored_run.run_id, limit=100, offset=0
    )

    assert len(stored_ids) == 1
    assert replay_flags == {False, True}
    assert repository.count_runs() == 1
    assert result_total == batch.result_count

    with sqlite3.connect(repository.database_path) as connection:
        key, fingerprint = connection.execute(
            "SELECT idempotency_key, request_fingerprint FROM validation_runs"
        ).fetchone()
    assert key == "n8n-concurrent-retry"
    assert fingerprint == "a" * 64


def test_empty_batch_is_persisted_with_zero_counts(
    tmp_path: Path, project_root: Path
) -> None:
    appointment_path = project_root / "data/sample/appointments.csv"
    documentation_path = project_root / "data/sample/documentation.csv"
    appointments = pd.read_csv(appointment_path, dtype=str, nrows=0)
    documentation = pd.read_csv(documentation_path, dtype=str, nrows=0)
    repository = SQLiteRunRepository(tmp_path / "validator.sqlite3")
    repository.initialize()
    service = ValidationRunService(
        repository, project_root / "config/validation_rules.json"
    )

    run = service.create_run(appointments, documentation, source="empty-test")
    total, results = repository.get_results(run.run_id, limit=10, offset=0)

    assert run.appointment_count == 0
    assert run.documentation_count == 0
    assert run.result_count == 0
    assert run.exception_count == 0
    assert total == 0
    assert results == []


def test_repository_rejects_unsupported_future_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "future.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA user_version = 99")

    with pytest.raises(PersistenceError, match="newer than supported"):
        SQLiteRunRepository(database_path).initialize()
