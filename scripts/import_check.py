"""
Deep import validation — tries to import every public module in the project.
Reports any ImportError / AttributeError with full traceback.
"""
import sys, importlib, traceback

sys.path.insert(0, '.')

MODULES = [
    # config
    "config.settings",
    "config.audio_config",
    "config.optical_config",
    "config.ai_config",
    "config.security_config",
    # app
    "app.config",
    "app.bootstrap",
    # core
    "core.exceptions",
    "core.clock",
    "core.events",
    "core.state_machine",
    "core.interfaces",
    # core.audio
    "core.audio.buffering",
    "core.audio.calibration",
    "core.audio.devices",
    "core.audio.capture",
    "core.audio.playback",
    "core.audio.audio_manager",
    "core.audio.device_manager",
    # core.dsp
    "core.dsp.filters",
    "core.dsp.signal_analysis",
    "core.dsp.synchronization",
    "core.dsp.modulation",
    "core.dsp.demodulation",
    "core.dsp.detection",
    "core.dsp.measurements",
    # core.protocol
    "core.protocol.message_types",
    "core.protocol.packet",
    "core.protocol.frame",
    "core.protocol.parser",
    "core.protocol.sequence",
    "core.protocol.session",
    "core.protocol.handshake",
    # core.error_correction
    "core.error_correction.crc",
    "core.error_correction.fec",
    "core.error_correction.interleaving",
    "core.error_correction.retransmission",
    # core.codec
    "core.codec.speech_codec",
    "core.codec.vad",
    "core.codec.encoder",
    "core.codec.decoder",
    "core.codec.voice_packetizer",
    # core.crypto
    "core.crypto.identity",
    "core.crypto.session_cipher",
    "core.crypto.authentication",
    "core.crypto.replay_protection",
    # core.channel
    "core.channel.base",
    "core.channel.acoustic_channel",
    "core.channel.optical_channel",
    # core.optical
    "core.optical.led_transmitter",
    "core.optical.brightness_detection",
    "core.optical.optical_sync",
    "core.optical.frame_decoder",
    "core.optical.camera_capture",
    # ai
    "ai.feature_extraction",
    "ai.channel.channel_selector",
    "ai.channel.quality_predictor",
    "ai.channel.failure_predictor",
    # communication
    "communication.floor_control",
    "communication.pairing",
    "communication.session",
    # services
    "services.communication_service",
    "services.diagnostics_service",
    # storage
    "storage.settings",
]

passed = []
failed = []

for mod in MODULES:
    try:
        importlib.import_module(mod)
        passed.append(mod)
        print(f"  OK  {mod}")
    except Exception:
        tb = traceback.format_exc()
        failed.append((mod, tb))
        print(f" FAIL {mod}")
        print(tb)

print(f"\n{'='*60}")
print(f"Results: {len(passed)} passed, {len(failed)} failed")
if failed:
    sys.exit(1)
