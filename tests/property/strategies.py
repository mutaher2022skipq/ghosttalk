"""
Shared Hypothesis strategies for the property-based tests.
"""
from hypothesis import strategies as st

from core.protocol.frame import MAX_PAYLOAD_SIZE
from core.protocol.message_types import MessageType, PacketFlag
from core.protocol.packet import Packet

u16 = st.integers(min_value=0, max_value=0xFFFF)
u32 = st.integers(min_value=0, max_value=0xFFFFFFFF)

flags = st.integers(min_value=0, max_value=0x1F).map(PacketFlag)
msg_types = st.sampled_from(list(MessageType))
payloads = st.binary(min_size=0, max_size=MAX_PAYLOAD_SIZE)

packets = st.builds(
    Packet,
    session_id=u32,
    sender_id=u16,
    seq_num=u16,
    msg_type=msg_types,
    payload=payloads,
    flags=flags,
)

keys32 = st.binary(min_size=32, max_size=32)
salts4 = st.binary(min_size=4, max_size=4)
