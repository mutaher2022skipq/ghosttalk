"""
Unit tests for SequenceManager — duplicate suppression and rollover.
"""
import pytest
from core.protocol.sequence import SequenceManager


def test_first_sequence_is_accepted():
    sm = SequenceManager()
    assert sm.validate_rx_seq(1) is True


def test_duplicate_is_rejected():
    sm = SequenceManager()
    sm.validate_rx_seq(5)
    assert sm.validate_rx_seq(5) is False


def test_next_tx_seq_increments():
    sm = SequenceManager(initial_tx_seq=1)
    n1 = sm.next_tx_seq()
    n2 = sm.next_tx_seq()
    assert n2 == n1 + 1


def test_rollover_skips_zero():
    """After 0xFFFF the next tx seq should wrap to 1, not 0."""
    sm = SequenceManager(initial_tx_seq=0xFFFE)
    sm.next_tx_seq()  # 0xFFFE
    sm.next_tx_seq()  # 0xFFFF
    n = sm.next_tx_seq()  # should be 1
    assert n == 1


def test_various_sequences_accepted():
    sm = SequenceManager()
    for i in range(1, 10):
        assert sm.validate_rx_seq(i) is True
