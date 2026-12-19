#include "ecg_acquisition.hpp"

#include <algorithm>

#include "error_handler.hpp"
#include "serial_debug.hpp"

#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
namespace config {
constexpr uint16_t ECG_SAMPLE_RATE_HZ = 100;
constexpr uint16_t ECG_WINDOW_SECONDS = 10;
constexpr int ADC_MAX = 4095;
constexpr uint8_t ECG_FLATLINE_MIN_DELTA = 2;
constexpr uint16_t ECG_LEAD_OFF_DEBOUNCE_MS = 100;
}
#endif

#if __has_include("cardiomon_pin_map.h")
#include "cardiomon_pin_map.h"
#else
namespace pins {
constexpr int ECG_ANALOG_PIN = 34;
constexpr int ECG_LO_PLUS_PIN = 32;
constexpr int ECG_LO_MINUS_PIN = 33;
constexpr bool ECG_LEAD_OFF_ACTIVE_HIGH = true;
}
#endif

namespace ecg_acquisition {
namespace {
constexpr size_t kMaxSamples = 1200; // supports up to 10s@120Hz; default 10s@100Hz uses 1000
int16_t g_samples[kMaxSamples];
size_t g_index = 0;
bool g_windowReady = false;
uint32_t g_t0Ms = 0;
uint32_t g_lastSampleMs = 0;
uint32_t g_sampleIntervalMs = 10;
uint32_t g_totalSamples = 0;
uint32_t g_droppedSamples = 0;
bool g_leadOff = false;
bool g_leadOffRaw = false;
uint32_t g_leadOffLastChangeMs = 0;
bool g_saturated = false;
int16_t g_minValue = 4095;
int16_t g_maxValue = 0;
uint16_t g_missingSamples = 0;

bool readLeadOff() {
  if (pins::ECG_LO_PLUS_PIN < 0 || pins::ECG_LO_MINUS_PIN < 0) return false;
  const int loPlus = digitalRead(pins::ECG_LO_PLUS_PIN);
  const int loMinus = digitalRead(pins::ECG_LO_MINUS_PIN);
  const bool active = pins::ECG_LEAD_OFF_ACTIVE_HIGH ? (loPlus == HIGH || loMinus == HIGH)
                                                      : (loPlus == LOW || loMinus == LOW);
  return active;
}

void resetWindow(uint32_t nowMs) {
  g_index = 0;
  g_windowReady = false;
  g_t0Ms = nowMs;
  g_saturated = false;
  g_minValue = 4095;
  g_maxValue = 0;
  g_missingSamples = 0;
}

} // namespace

void begin() {
  const uint16_t hz = config::ECG_SAMPLE_RATE_HZ == 0 ? 100 : config::ECG_SAMPLE_RATE_HZ;
  g_sampleIntervalMs = max<uint32_t>(2, 1000UL / hz);

  // ADC setup. ESP32 Arduino defaults are used; attenuation may need tuning for AD8232 output.
  analogReadResolution(12); // 0..4095
#if defined(ARDUINO_ARCH_ESP32)
  analogSetPinAttenuation(pins::ECG_ANALOG_PIN, ADC_11db); // PROPOSED for ~0-3.3V range
#endif

  if (pins::ECG_LO_PLUS_PIN >= 0) pinMode(pins::ECG_LO_PLUS_PIN, INPUT);
  if (pins::ECG_LO_MINUS_PIN >= 0) pinMode(pins::ECG_LO_MINUS_PIN, INPUT);

  g_lastSampleMs = millis();
  resetWindow(g_lastSampleMs);
  serial_debug::logf("INFO", "ECG init pin=%d fs_hz=%u window_s=%u", pins::ECG_ANALOG_PIN, hz,
                     (unsigned)config::ECG_WINDOW_SECONDS);
  serial_debug::logf("WARN", "ECG unit is raw adc_counts (NOT calibrated mV). PTB-XL mV replay remains the genuine inference path.");
}

void tick(uint32_t nowMs) {
  // Debounce lead-off status.
  const bool rawLeadOff = readLeadOff();
  if (rawLeadOff != g_leadOffRaw) {
    g_leadOffRaw = rawLeadOff;
    g_leadOffLastChangeMs = nowMs;
  }
  if ((nowMs - g_leadOffLastChangeMs) >= config::ECG_LEAD_OFF_DEBOUNCE_MS) {
    g_leadOff = g_leadOffRaw;
  }

  const uint16_t windowSamples = min<uint16_t>(kMaxSamples,
                                               (uint16_t)(config::ECG_SAMPLE_RATE_HZ * config::ECG_WINDOW_SECONDS));
  if (windowSamples == 0) return;

  while ((nowMs - g_lastSampleMs) >= g_sampleIntervalMs) {
    g_lastSampleMs += g_sampleIntervalMs;

    if (g_index >= windowSamples) {
      g_windowReady = true;
      break;
    }

    int raw = 0;
    if (g_leadOff) {
      // Preserve timing but mark sample as missing/invalid due to electrode disconnect.
      raw = 0;
      g_missingSamples++;
    } else {
      raw = analogRead(pins::ECG_ANALOG_PIN);
      if (raw < 0) raw = 0;
      if (raw > config::ADC_MAX) raw = config::ADC_MAX;
      // Saturation/clipping heuristic (rail hits).
      if (raw <= 2 || raw >= (config::ADC_MAX - 2)) {
        g_saturated = true;
      }
    }

    const int16_t value = static_cast<int16_t>(raw);
    g_samples[g_index++] = value;
    g_totalSamples++;

    if (!g_leadOff) {
      if (value < g_minValue) g_minValue = value;
      if (value > g_maxValue) g_maxValue = value;
    }

    if (g_index >= windowSamples) {
      g_windowReady = true;
      break;
    }

    // Guard against spiral of death if loop stalls.
    if ((nowMs - g_lastSampleMs) > (g_sampleIntervalMs * windowSamples)) {
      g_droppedSamples++;
      g_lastSampleMs = nowMs;
      error_handler::record(error_handler::Severity::Warning, "ecg_sampling_lag",
                            "Sampling fell behind; window may be incomplete");
      break;
    }
  }
}

bool hasWindow() { return g_windowReady; }

EcgWindow takeWindow(float movementMilliG) {
  EcgWindow w;
  if (!g_windowReady) return w;
  w.ready = true;
  w.t0Ms = g_t0Ms;
  w.windowMs = (uint32_t)config::ECG_WINDOW_SECONDS * 1000UL;
  w.fsHz = config::ECG_SAMPLE_RATE_HZ;
  w.nSamples = static_cast<uint16_t>(g_index);
  w.leadOff = g_leadOff;
  w.saturated = g_saturated;
  w.flatline = (!g_leadOff && (g_maxValue - g_minValue) <= config::ECG_FLATLINE_MIN_DELTA);
  w.missingSamples = g_missingSamples;
  w.minValue = g_minValue;
  w.maxValue = g_maxValue;
  w.samples = g_samples;
  w.quality = signal_quality::assessEcgWindow(g_samples, g_index, g_leadOff, movementMilliG);

  // Start next window immediately.
  resetWindow(millis());
  return w;
}

uint32_t sampleCount() { return g_totalSamples; }
uint32_t droppedSamples() { return g_droppedSamples; }

} // namespace ecg_acquisition
