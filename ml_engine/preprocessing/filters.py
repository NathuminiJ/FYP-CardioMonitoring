"""ECG filtering for the offline research pipeline and the causal (streaming) wearable pathway.

Offline research pipeline (PTB-XL, complete 10-s records):
    Butterworth high-pass (0.5 Hz, order 2) cascaded with a Butterworth low-pass (40 Hz, order 4), applied with
    ``scipy.signal.sosfiltfilt``. Forward-backward filtering has zero phase, so waves are not shifted in time.
    Squaring the magnitude response moves the effective -3 dB high-pass corner to about 0.62 Hz, which is within
    the 0.67 Hz limit that the AHA/ACCF/HRS recommendations (Kligfield et al. 2007) allow for zero-phase filters.

Streaming wearable pathway (live AD8232 data):
    the same second-order sections applied causally with ``scipy.signal.sosfilt`` and carried filter state
    (:class:`CausalStreamingFilter`). This filter has non-zero, frequency-dependent phase delay, so morphology
    measured live is not numerically identical to the offline research features. The difference is quantified by
    ``ml_engine.pipeline.st_analysis``.

No mains notch filter is applied. At 100 Hz the Nyquist frequency is 50 Hz, so a 50 Hz notch would sit exactly at
Nyquist and is ill-defined, and a 60 Hz notch would be above Nyquist. The 40 Hz low-pass already attenuates the
band in which mains interference would alias.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy import signal

from ml_engine.config import FilterConfig


class FilterConfigError(ValueError):
    """Invalid sampling frequency or cut-off configuration."""


def validate_filter_config(config: FilterConfig) -> None:
    fs = config.fs_hz
    if not isinstance(fs, int | float) or not math.isfinite(fs) or fs <= 0:
        raise FilterConfigError(f"sampling frequency must be a positive finite number, got {fs!r}")
    nyquist = fs / 2.0
    for name, cutoff, order in (
        ("high-pass", config.highpass_hz, config.highpass_order),
        ("low-pass", config.lowpass_hz, config.lowpass_order),
    ):
        if cutoff is None:
            continue
        if not math.isfinite(cutoff) or not 0 < cutoff < nyquist:
            raise FilterConfigError(f"{name} cut-off {cutoff} Hz must lie in (0, {nyquist}) Hz for fs={fs} Hz")
        if int(order) != order or order < 1 or order > 8:
            raise FilterConfigError(f"{name} order must be an integer in 1-8, got {order}")
    if config.highpass_hz is not None and config.lowpass_hz is not None and config.highpass_hz >= config.lowpass_hz:
        raise FilterConfigError("high-pass cut-off must be below the low-pass cut-off")
    if config.highpass_hz is None and config.lowpass_hz is None:
        raise FilterConfigError("at least one cut-off is required")


def design_sos(config: FilterConfig) -> np.ndarray:
    """Second-order sections of the cascaded Butterworth filters (a fresh copy of the cached design)."""
    return _design_sos_cached(config).copy()


@lru_cache(maxsize=32)
def _design_sos_cached(config: FilterConfig) -> np.ndarray:
    validate_filter_config(config)
    sections = []
    if config.highpass_hz is not None:
        sections.append(
            signal.butter(config.highpass_order, config.highpass_hz, btype="highpass", fs=config.fs_hz, output="sos")
        )
    if config.lowpass_hz is not None:
        sections.append(
            signal.butter(config.lowpass_order, config.lowpass_hz, btype="lowpass", fs=config.fs_hz, output="sos")
        )
    return np.vstack(sections)


def _fill_gaps(column: np.ndarray, max_missing_fraction: float) -> tuple[np.ndarray, np.ndarray] | None:
    finite = np.isfinite(column)
    if finite.all():
        return column, finite
    if finite.mean() < 1 - max_missing_fraction or finite.sum() < 2:
        return None
    index = np.arange(column.size)
    filled = column.copy()
    filled[~finite] = np.interp(index[~finite], index[finite], column[finite])
    return filled, finite


def apply_filter(
    data: np.ndarray, config: FilterConfig, *, zero_phase: bool | None = None, max_missing_fraction: float = 0.05
) -> np.ndarray:
    """Filter a 1-D signal or a ``(n_samples, n_leads)`` array along the time axis.

    Short gaps of invalid samples (up to ``max_missing_fraction`` of a lead) are linearly interpolated so that the
    filter can run, and are set back to ``NaN`` in the output. Leads with more missing data are returned as all
    ``NaN`` (the quality module reports them as unusable). The input array is never modified.
    """
    array = np.asarray(data, dtype=np.float64)
    if array.ndim not in (1, 2):
        raise ValueError(f"expected a 1-D or 2-D signal, got shape {array.shape}")
    two_d = array if array.ndim == 2 else array[:, None]
    sos = design_sos(config)
    use_zero_phase = config.zero_phase if zero_phase is None else zero_phase
    minimum = 3 * (2 * sos.shape[0] + 1)
    if two_d.shape[0] <= minimum:
        raise ValueError(f"signal too short for filtering: {two_d.shape[0]} samples (need > {minimum})")
    output = np.full_like(two_d, np.nan)
    for lead in range(two_d.shape[1]):
        prepared = _fill_gaps(two_d[:, lead], max_missing_fraction)
        if prepared is None:
            continue
        column, finite = prepared
        if use_zero_phase:
            filtered = signal.sosfiltfilt(sos, column)
        else:
            filtered = signal.sosfilt(sos, column, zi=signal.sosfilt_zi(sos) * column[0])[0]
        filtered[~finite] = np.nan
        output[:, lead] = filtered
    return output if array.ndim == 2 else output[:, 0]


class CausalStreamingFilter:
    """Stateful causal band-pass for sample-by-sample or block-wise streaming data (wearable pathway).

    The internal state is initialised to the steady state for the first sample received, which avoids the large
    start-up transient a zero initial state would produce for a signal with a DC offset.
    """

    def __init__(self, config: FilterConfig, n_channels: int = 1) -> None:
        if n_channels < 1:
            raise ValueError("n_channels must be >= 1")
        self.config = config
        self.sos = design_sos(config)
        self.n_channels = n_channels
        self._zi_unit = signal.sosfilt_zi(self.sos)
        self._state: np.ndarray | None = None

    def reset(self) -> None:
        self._state = None

    def process(self, block: np.ndarray) -> np.ndarray:
        samples = np.asarray(block, dtype=np.float64)
        squeeze = samples.ndim == 1
        if squeeze:
            samples = samples[:, None]
        if samples.ndim != 2 or samples.shape[1] != self.n_channels:
            raise ValueError(f"expected shape (n, {self.n_channels}), got {np.asarray(block).shape}")
        if samples.shape[0] == 0:
            return samples[:, 0] if squeeze else samples
        if not np.isfinite(samples).all():
            raise ValueError("streaming filter input contains non-finite values; gate them upstream")
        if self._state is None:
            self._state = self._zi_unit[:, :, None] * samples[0][None, None, :]
        output, self._state = signal.sosfilt(self.sos, samples, axis=0, zi=self._state)
        return output[:, 0] if squeeze else output


def frequency_response(config: FilterConfig, n_points: int = 2048) -> dict[str, np.ndarray]:
    """Magnitude and group delay of the single-pass filter and the magnitude of the zero-phase (squared) version."""
    sos = design_sos(config)
    frequencies, response = signal.sosfreqz(sos, worN=n_points, fs=config.fs_hz)
    magnitude = np.abs(response)
    with np.errstate(divide="ignore"):
        single_db = 20 * np.log10(np.maximum(magnitude, 1e-12))
        zero_phase_db = 20 * np.log10(np.maximum(magnitude**2, 1e-12))
    phase = np.unwrap(np.angle(response))
    group_delay_s = -np.gradient(phase, 2 * np.pi * frequencies)
    return {
        "frequency_hz": frequencies,
        "single_pass_db": single_db,
        "zero_phase_db": zero_phase_db,
        "group_delay_ms": group_delay_s * 1000.0,
    }


def effective_cutoffs(config: FilterConfig) -> dict[str, float | None]:
    """-3 dB corner frequencies of the causal (single-pass) and the zero-phase (forward-backward) responses."""
    response = frequency_response(config, n_points=20000)
    result: dict[str, float | None] = {}
    for key in ("single_pass_db", "zero_phase_db"):
        db = response[key]
        frequencies = response["frequency_hz"]
        passband = np.where(db >= -3.0)[0]
        if passband.size == 0:
            result[f"{key}_lower_3db_hz"] = None
            result[f"{key}_upper_3db_hz"] = None
            continue
        result[f"{key}_lower_3db_hz"] = float(frequencies[passband[0]]) if config.highpass_hz else None
        result[f"{key}_upper_3db_hz"] = float(frequencies[passband[-1]]) if config.lowpass_hz else None
    return result
