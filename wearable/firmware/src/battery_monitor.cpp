#include "battery_monitor.hpp"

#include <cmath>

#include "config_compat.hpp"
#include "error_handler.hpp"
#include "pin_map_compat.hpp"

namespace battery_monitor {
namespace {
BatteryReading g_latest;
uint32_t g_lastReadMs = 0;
constexpr uint32_t kReadIntervalMs = 10000;
} // namespace

void begin() {
  g_latest = BatteryReading{};
  g_latest.enabled = config::BATTERY_MONITOR_ENABLED;
  if (!g_latest.enabled) {
    g_latest.status = "disabled";
    return;
  }
  if (pins::BATTERY_ADC_PIN < 0) {
    error_handler::record(error_handler::Severity::Warning, "battery_pin_invalid",
                          "Battery monitor enabled but pin is negative");
    g_latest.status = "sensor_error";
    return;
  }
  pinMode(pins::BATTERY_ADC_PIN, INPUT);
  analogReadResolution(12);
  g_latest.status = "warming_up";
}

void tick(uint32_t nowMs) {
  if (!g_latest.enabled || pins::BATTERY_ADC_PIN < 0) return;
  if ((nowMs - g_lastReadMs) < kReadIntervalMs) return;
  g_lastReadMs = nowMs;

  const int raw = analogRead(pins::BATTERY_ADC_PIN);
  if (raw < 0 || raw > config::ADC_MAX) {
    g_latest.valid = false;
    g_latest.status = "sensor_error";
    return;
  }
  const float pinVolts = (static_cast<float>(raw) / static_cast<float>(config::ADC_MAX))
                       * (config::ADC_VREF_MV / 1000.0f);
  if (config::BATTERY_R2_OHMS <= 0.0f) {
    g_latest.valid = false;
    g_latest.status = "sensor_error";
    return;
  }
  const float batteryVolts = pinVolts
      * (config::BATTERY_R1_OHMS + config::BATTERY_R2_OHMS) / config::BATTERY_R2_OHMS;
  const float span = config::BATTERY_FULL_V - config::BATTERY_EMPTY_V;
  if (span <= 0.0f) {
    g_latest.valid = false;
    g_latest.status = "sensor_error";
    return;
  }
  float percent = ((batteryVolts - config::BATTERY_EMPTY_V) / span) * 100.0f;
  if (percent < 0.0f) percent = 0.0f;
  if (percent > 100.0f) percent = 100.0f;
  g_latest.voltageV = batteryVolts;
  g_latest.percent = percent;
  g_latest.valid = true;
  g_latest.status = "ok";
  g_latest.lastUpdateMs = nowMs;
}

BatteryReading latest() { return g_latest; }

} // namespace battery_monitor
