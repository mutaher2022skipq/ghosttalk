"""
GhostTalk DSP Architecture
"""
from .filters import BandpassFilter, AutomaticGainControl
from .signal_analysis import SignalAnalyzer
from .synchronization import SyncDetector, BARKER_13, BARKER_13_BITS
from .modulation import AcousticModulator
from .demodulation import AcousticDemodulator

__all__ = [
    "BandpassFilter",
    "AutomaticGainControl",
    "SignalAnalyzer",
    "SyncDetector",
    "BARKER_13",
    "BARKER_13_BITS",
    "AcousticModulator",
    "AcousticDemodulator",
]
