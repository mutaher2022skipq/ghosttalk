"""
Anti-Replay Attack Protection
"""
from typing import Set


class ReplayProtectionWindow:
    """Sliding window replay attack detector (RFC 6479 / IPsec style)."""

    def __init__(self, window_size: int = 128) -> None:
        self.window_size = window_size
        self.max_seen_seq = -1
        self.seen_seqs: Set[int] = set()

    def check_and_update(self, seq: int) -> bool:
        """
        Returns True if sequence number is accepted (not replayed or too old).
        Returns False if sequence number is rejected.
        """
        if seq in self.seen_seqs:
            return False

        if seq < self.max_seen_seq - self.window_size:
            return False

        self.seen_seqs.add(seq)
        if seq > self.max_seen_seq:
            self.max_seen_seq = seq

        # Prune old sequence numbers
        cutoff = self.max_seen_seq - self.window_size
        self.seen_seqs = {s for s in self.seen_seqs if s >= cutoff}
        return True
