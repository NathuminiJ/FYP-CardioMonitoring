#include "max30102_acquisition.hpp"

#include <Wire.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"

#include "error_handler.hpp"
#include "serial_debug.hpp"
#include "signal_quality.hpp"

#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
namespace config { constexpr uint32_t MAX30102_POLL_INTERVAL_MS = 20; }
#endif

#if __has_include("cardiomon_pin_map.h")
#include "cardiomon_pin_map.h"
#else
namespace pins { constexpr int I2C_SDA_PIN = 21; constexpr int I2C_SCL_PIN = 22; constexpr uint32_t I2C_FREQ_HZ = 100000; }
#endif

namespace max30102_acquisition {
namespace {
MAX30105 g_sensor;
Max30102Reading g_latest;
uint32_t g_lastPollMs = 0;
uint32_t g_lastComputeMs = 0;

constexpr uint16_t kBufferLength = 100; // 100 samples @ ~25Hz = 4s window for algorithm
uint32_t g_irBuffer[kBufferLength];
uint32_t g_redBuffer[kBufferLength];
uint16_t g_index = 0;
bool g_bufferFilled = false;

bool fingerPresent(uint32_t irValue) {
  // Heuristic threshold; depends on sensor/placement. PROPOSED/UNVERIFIED.
  return irValue > 50000;
}
}

void begin() {
  g_latest = Max30102Reading{};
  Wire.begin(pins::I2C_SDA_PIN, pins::I2C_SCL_PIN);
  Wire.setClock(pins::I2C_FREQ_HZ);

  if (!g_sensor.begin(Wire, I2C_SPEED_STANDARD)) {
    g_latest.sensorOk = false;
    g_latest.status = "sensor_error";
    error_handler::record(error_handler::Severity::Error, "sensor_error", "MAX30102 not detected on I2C");
    return;
  }

  // Conservative settings for prototype bench use; tune during hardware validation.
  // powerLevel, sampleAverage, ledMode, sampleRate, pulseWidth, adcRange
  g_sensor.setup(60, 4, 2, 100, 411, 4096);
  g_sensor.setPulseAmplitudeRed(0x2A);
  g_sensor.setPulseAmplitudeIR(0x2A);
  g_sensor.setPulseAmplitudeGreen(0);

  g_latest.sensorOk = true;
  g_latest.status = "warming_up";
  g_latest.warmup = true;
  g_latest.note = "experimental_unvalidated";
  serial_debug::logf("INFO", "MAX30102 init ok (experimental HR/SpO2, not clinically validated)");
}

void tick(uint32_t nowMs) {
  if (!g_latest.sensorOk) return;
  if ((nowMs - g_lastPollMs) < config::MAX30102_POLL_INTERVAL_MS) return;
  g_lastPollMs = nowMs;

  g_sensor.check();
  while (g_sensor.available()) {
    const uint32_t ir = g_sensor.getIR();
    const uint32_t red = g_sensor.getRed();
    g_sensor.nextSample();

    g_latest.ir = (float)ir;
    g_latest.red = (float)red;
    g_latest.lastUpdateMs = nowMs;
    g_latest.fingerDetected = fingerPresent(ir);

    if (!g_latest.fingerDetected) {
      g_latest.warmup = false;
      g_latest.hrValid = false;
      g_latest.spo2Valid = false;
      g_latest.heartRateBpm = NAN;
      g_latest.spo2Percent = NAN;
      g_latest.status = "no_contact";
      // Do not fabricate readings. Reset buffer so stale data is not reused.
      g_index = 0;
      g_bufferFilled = false;
      continue;
    }

    g_irBuffer[g_index] = ir;
    g_redBuffer[g_index] = red;
    g_index++;
    if (g_index >= kBufferLength) {
      g_index = 0;
      g_bufferFilled = true;
    }
  }

  // Compute every ~1s once buffer has enough data.
  if (g_latest.fingerDetected && g_bufferFilled && (nowMs - g_lastComputeMs) >= 1000) {
    g_lastComputeMs = nowMs;
    int32_t spo2 = 0;
    int8_t spo2Valid = 0;
    int32_t hr = 0;
    int8_t hrValid = 0;

    maxim_heart_rate_and_oxygen_saturation(
        g_irBuffer, kBufferLength, g_redBuffer,
        &spo2, &spo2Valid, &hr, &hrValid);

    g_latest.warmup = false;
    g_latest.hrValid = (hrValid == 1 && hr >= 20 && hr <= 250);
    g_latest.spo2Valid = (spo2Valid == 1 && spo2 >= 50 && spo2 <= 100);

    if (g_latest.hrValid) g_latest.heartRateBpm = (float)hr;
    else g_latest.heartRateBpm = NAN;

    if (g_latest.spo2Valid) g_latest.spo2Percent = (float)spo2;
    else g_latest.spo2Percent = NAN;

    g_latest.status = (g_latest.hrValid || g_latest.spo2Valid) ? "ok" : "invalid";
  } else if (g_latest.fingerDetected && !g_bufferFilled) {
    g_latest.status = "warming_up";
    g_latest.warmup = true;
  }
}

Max30102Reading latest() { return g_latest; }

} // namespace max30102_acquisition
