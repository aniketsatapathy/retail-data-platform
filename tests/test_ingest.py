"""Tests for the file checks in src/ingest.py. They need no database."""

import pytest

from src.ingest import IngestionError, count_records, validate_file


def make_csv(folder, content, encoding="utf-8"):
    path = folder / "sample.csv"
    path.write_bytes(content.encode(encoding))
    return path


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(IngestionError, match="File not found"):
        validate_file(tmp_path / "absent.csv", ["id"])


def test_missing_column_is_named(tmp_path):
    path = make_csv(tmp_path, "id\n1\n")
    with pytest.raises(IngestionError, match="price"):
        validate_file(path, ["id", "price"])


def test_reordered_columns_are_rejected(tmp_path):
    path = make_csv(tmp_path, "price,id\n9,1\n")
    with pytest.raises(IngestionError, match="order changed"):
        validate_file(path, ["id", "price"])


def test_invisible_marker_at_file_start_is_ignored(tmp_path):
    path = make_csv(tmp_path, "id\n1\n", encoding="utf-8-sig")
    validate_file(path, ["id"])


def test_line_break_inside_a_review_is_one_record(tmp_path):
    path = make_csv(tmp_path, 'id,comment\n1,"good\nfast"\n2,ok\n')
    assert count_records(path) == 2
