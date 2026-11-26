package com.ghosttalk.app.communication

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/**
 * TRANSMITTING = TALK held, recording the voice message.
 * SENDING      = TALK released, the message is being played on air.
 */
enum class FloorState { IDLE, TRANSMITTING, SENDING, RECEIVING }

/**
 * Half-duplex Push-to-Talk floor control state machine.
 * Mirrors Python's FloorControl exactly.
 */
class FloorControl(private val maxTalkSeconds: Float = 15f) {

    private val _state = MutableStateFlow(FloorState.IDLE)
    val state: StateFlow<FloorState> = _state

    private var talkStartTime = 0L

    fun requestFloor(): Boolean {
        val current = _state.value
        if (current != FloorState.IDLE) return false
        _state.value = FloorState.TRANSMITTING
        talkStartTime = System.currentTimeMillis()
        return true
    }

    fun releaseFloor() {
        if (_state.value == FloorState.TRANSMITTING) {
            _state.value = FloorState.IDLE
        }
    }

    fun beginSending() {
        _state.value = FloorState.SENDING
    }

    fun finishSending() {
        if (_state.value == FloorState.SENDING) {
            _state.value = FloorState.IDLE
        }
    }

    fun grantPeerFloor() {
        _state.value = FloorState.RECEIVING
    }

    fun releasePeerFloor() {
        if (_state.value == FloorState.RECEIVING) {
            _state.value = FloorState.IDLE
        }
    }

    /** Returns true if timeout triggered and floor was released */
    fun checkTimeout(): Boolean {
        if (_state.value == FloorState.TRANSMITTING) {
            val elapsed = (System.currentTimeMillis() - talkStartTime) / 1000f
            if (elapsed > maxTalkSeconds) {
                releaseFloor()
                return true
            }
        }
        return false
    }
}
