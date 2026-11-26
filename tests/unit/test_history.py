"""
Unit tests for MessageHistory storage.
"""
import os
import tempfile
import pytest
from storage.history import MessageHistory


@pytest.fixture
def tmp_history(tmp_path):
    path = str(tmp_path / "history.json")
    return MessageHistory(path=path, max_entries=10)


def test_record_and_retrieve(tmp_history):
    tmp_history.record("TX", "CAFE", "PEER01", "TEXT", "Hello world", success=True)
    entries = tmp_history.recent()
    assert len(entries) == 1
    assert entries[0].direction == "TX"
    assert entries[0].payload_preview == "Hello world"


def test_max_entries_enforced(tmp_history):
    for i in range(15):
        tmp_history.record("RX", "CAFE", "PEER01", "TEXT", f"msg {i}")
    assert len(tmp_history) == 10  # max_entries=10


def test_clear_wipes_history(tmp_history):
    tmp_history.record("TX", "CAFE", "PEER01", "TEXT", "test")
    tmp_history.clear()
    assert len(tmp_history) == 0


def test_persistence_across_instances(tmp_path):
    path = str(tmp_path / "hist.json")
    h1 = MessageHistory(path=path, max_entries=20)
    h1.record("TX", "ABCD", "P1", "TEXT", "persisted message")
    # New instance loading same file
    h2 = MessageHistory(path=path, max_entries=20)
    entries = h2.recent()
    assert len(entries) == 1
    assert entries[0].payload_preview == "persisted message"


def test_payload_truncated_to_120_chars(tmp_history):
    long_msg = "X" * 200
    tmp_history.record("TX", "CAFE", "PEER01", "TEXT", long_msg)
    entries = tmp_history.recent()
    assert len(entries[0].payload_preview) == 120
