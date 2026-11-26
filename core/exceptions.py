"""
GhostTalk System Exceptions
"""

class GhostTalkError(Exception):
    """Base exception for all GhostTalk errors."""
    pass

class HardwareError(GhostTalkError):
    """Raised on audio or camera hardware failure."""
    pass

class ModulationError(GhostTalkError):
    """Raised on DSP or modulation breakdown."""
    pass

class FrameParsingError(GhostTalkError):
    """Raised when incoming frame fails CRC or header validation."""
    pass

class SecurityViolationError(GhostTalkError):
    """Raised on tampering, decryption failure, or replay detection."""
    pass

class HandoverError(GhostTalkError):
    """Raised when channel negotiation or switching fails."""
    pass
