"""
Sequence Number Management and Duplicate Suppression
"""
from typing import Set


class SequenceManager:
    """Tracks transmit and receive sequence numbers with sliding duplicate window."""

    def __init__(self, initial_tx_seq: int = 1, window_size: int = 256) -> None:
        self.tx_seq = initial_tx_seq
        self.last_rx_seq = 0
        self.window_size = window_size
        self._seen_rx_seqs: Set[int] = set()

    def next_tx_seq(self) -> int:
        seq = self.tx_seq
        self.tx_seq = (self.tx_seq + 1) & 0xFFFF
        if self.tx_seq == 0:
            self.tx_seq = 1
        return seq

    def validate_rx_seq(self, seq: int) -> bool:
        """Returns True if sequence number is valid and not a duplicate."""
        if seq in self._seen_rx_seqs:
            return False  # Duplicate

        if self.last_rx_seq > 0:
            # Check if too old (outside window)
            diff = (seq - self.last_rx_seq) & 0xFFFF
            if diff > 0x8000 and (self.last_rx_seq - seq) > self.window_size:
                return False

        self._seen_rx_seqs.add(seq)
        self.last_rx_seq = seq

        # Prune old sequences
        if len(self._seen_rx_seqs) > self.window_size * 2:
            cutoff = (self.last_rx_seq - self.window_size) & 0xFFFF
            self._seen_rx_seqs = {s for s in self._seen_rx_seqs if ((self.last_rx_seq - s) & 0xFFFF) < self.window_size}

        return True
