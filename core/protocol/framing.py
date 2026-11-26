"""
Physical-Layer Framing Definitions and Serialization
"""
from .frame import (
    FrameEncoder,
    FrameDecoder,
    FrameError,
    PREAMBLE_BYTES,
    SYNC_WORD,
    FRAME_TRAILER,
    HEADER_FORMAT,
    HEADER_SIZE,
)

__all__ = [
    "FrameEncoder",
    "FrameDecoder",
    "FrameError",
    "PREAMBLE_BYTES",
    "SYNC_WORD",
    "FRAME_TRAILER",
    "HEADER_FORMAT",
    "HEADER_SIZE",
]
