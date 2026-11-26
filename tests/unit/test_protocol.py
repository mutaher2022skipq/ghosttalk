"""
Unit Tests for Packet Protocol, Frame Serialization, and Stream Parser
"""
from core.protocol.packet import Packet
from core.protocol.message_types import MessageType, PacketFlag
from core.protocol.frame import FrameEncoder, FrameDecoder, PREAMBLE_BYTES, SYNC_WORD
from core.protocol.parser import StreamParser


def test_packet_creation_and_summary():
    pkt = Packet(
        session_id=0x12345678,
        sender_id=0xABCD,
        seq_num=5,
        msg_type=MessageType.TEXT_MESSAGE,
        flags=PacketFlag.ENCRYPTED | PacketFlag.REQUIRES_ACK,
        payload=b"Hello Acoustic World",
    )
    assert pkt.is_encrypted is True
    assert pkt.requires_ack is True
    assert pkt.payload_length == len(b"Hello Acoustic World")
    assert "TEXT_MESSAGE" in pkt.summary()


def test_frame_encoding_and_decoding():
    pkt = Packet(
        session_id=0xAABBCCDD,
        sender_id=0x1122,
        seq_num=42,
        msg_type=MessageType.TALK_START,
        payload=b"",
    )
    frame = FrameEncoder.encode(pkt)
    assert frame.startswith(PREAMBLE_BYTES + SYNC_WORD)

    decoded_pkt, consumed = FrameDecoder.decode_single_frame(frame)
    assert decoded_pkt is not None
    assert consumed == len(frame)
    assert decoded_pkt.session_id == pkt.session_id
    assert decoded_pkt.sender_id == pkt.sender_id
    assert decoded_pkt.seq_num == pkt.seq_num
    assert decoded_pkt.msg_type == MessageType.TALK_START


def test_stream_parser_multiple_frames():
    p1 = Packet(session_id=1, sender_id=2, seq_num=1, msg_type=MessageType.DISCOVERY, payload=b"DEV1")
    p2 = Packet(session_id=1, sender_id=2, seq_num=2, msg_type=MessageType.PAIR_REQUEST, payload=b"REQ")

    f1 = FrameEncoder.encode(p1)
    f2 = FrameEncoder.encode(p2)

    # Stream with noise garbage before and between frames
    stream = b"NOISE_GARBAGE_123" + f1 + b"JUNK_CHANNEL_BLIP" + f2

    parser = StreamParser()
    extracted = parser.feed(stream)

    assert len(extracted) == 2
    assert extracted[0].msg_type == MessageType.DISCOVERY
    assert extracted[0].payload == b"DEV1"
    assert extracted[1].msg_type == MessageType.PAIR_REQUEST
    assert extracted[1].payload == b"REQ"
