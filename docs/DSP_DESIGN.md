# GhostTalk Digital Signal Processing (DSP) Design

## 1. Acoustic Channel Physics
Acoustic transmission over air between commodity smartphone/laptop speakers and microphones is constrained by:
- **Speaker Frequency Roll-off**: Ordinary laptop and phone speakers drop sharply below 300 Hz and above 8000 Hz. Resonant peak typically sits between 1.2 kHz and 3.5 kHz.
- **Microphone Sensitivity**: Internal noise floor and room reverberation create acoustic multipath with decay times between 50 ms and 200 ms.
- **Inaudibility vs Reliability**: High ultrasonic frequencies (18 kHz - 22 kHz) attenuate drastically over small distances and are distorted or low-pass filtered by many mobile microphones. GhostTalk deliberately uses the audible acoustic range (1.4 kHz to 2.4 kHz) for maximum physical reliability.

## 2. Modulation: Continuous-Phase FSK (CPFSK)
GhostTalk employs Continuous-Phase Binary Frequency Shift Keying (CP-BFSK):
- **Mark Frequency ($f_1$)**: 1800 Hz (Represents binary `1`)
- **Space Frequency ($f_0$)**: 2200 Hz (Represents binary `0`)
- **Pilot Sync Frequency ($f_p$)**: 1400 Hz
- **Symbol Rate**: Configurable from 50 to 200 baud (default 100 baud = 10 ms per symbol).

### Phase Continuity:
Abrupt frequency switching creates high-frequency spectral splatter and audible clicking. GhostTalk maintains phase continuity across symbol transitions:
$$\theta[n] = \theta_{end}[n-1] + 2\pi f_{symbol} \frac{n}{F_s}$$

### Pulse Window Shaping:
A Hann/raised-cosine taper is applied to the first and last 10% of each symbol period to ensure a band-limited acoustic spectrum.

## 3. Demodulation: Non-Coherent Quadrature Correlators
Because speaker distance and multipath introduce unknown phase shifts $\phi$, coherent detection is unreliable. GhostTalk computes non-coherent quadrature energy for candidate frequencies over each symbol interval:

$$I_k = \sum_{n=0}^{N-1} x[n] \cos\left(2\pi f_k \frac{n}{F_s}\right)$$
$$Q_k = \sum_{n=0}^{N-1} x[n] \sin\left(2\pi f_k \frac{n}{F_s}\right)$$
$$\text{Energy}(f_k) = I_k^2 + Q_k^2$$

The soft bit decision metric is normalized:
$$M = \frac{\text{Energy}(f_1) - \text{Energy}(f_0)}{\text{Energy}(f_1) + \text{Energy}(f_0) + \epsilon}$$
$M > 0 \implies \text{Bit } 1$, otherwise $\text{Bit } 0$.

## 4. Frame Synchronization: 13-Bit Barker Code
Before the payload, transmitter sends an alternating 13-bit Barker sequence:
`[+1, +1, +1, +1, +1, -1, -1, +1, +1, -1, +1, -1, +1]`

The receiver correlates demodulated soft metrics with the Barker reference:
$$R[m] = \sum_{k=0}^{12} M[m+k] \cdot \text{Barker}[k]$$
When normalized correlation exceeds the 0.65 threshold, the frame boundary is locked with sample accuracy.
