#include "temperature_acquisition.hpp"

#include <OneWire.h>
#include <DallasTemperature.h>

#include "error_handler.hpp"
#include "serial_debug.hpp"

#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
namespace config { constexpr uint32_t TEMP_READ_INTERVAL_MS = 5000; }
#endif

#if __has_include("cardiomon_pin_map.h")
#include "cardiomon_pin_map.h"
#else
namespace pins { constexpr int DS18B20_PIN = 4; }
#endif

namespace temperature_acquisition {
namespace {
OneWire g_oneWire(pins::DS18B20_PIN);
DallasTemperature g_sensor(&g_oneWire);
TemperatureReading g_latest;
uint32_t g_lastRequestMs = 0;
uint32_t g_lastReadMs = 0;
bool g_conversionRequested = false;
constexpr uint16_t kConversionMs = 750; // 12-bit default
}

void begin() {
  g_latest = TemperatureReading{};
  g_sensor.begin();
  const int count = g_sensor.getDeviceCount();
  if (count < 1) {
    g_latest.sensorOk = false;
    g_latest.status = "sensor_error";
    error_handler::record(error_handler::Severity::Error, "sensor_error", "DS18B20 not detected");
    return;
  }
  g_sensor.setWaitForConversion(false); // non-blocking
  g_latest.sensorOk = true;
  g_latest.status = "warming_up";
  serial_debug::logf("INFO", "DS18B20 init ok count=%d (skin temp, not core body temp)", count);
}

void tick(uint32_t nowMs) {
  if (!g_latest.sensorOk) return;

  if (!g_conversionRequested && (nowMs - g_lastReadMs) >= config::TEMP_READ_INTERVAL_MS) {
    g_sensor.requestTemperatures();
    g_lastRequestMs = nowMs;
    g_conversionRequested = true;
    return;
  }

  if (g_conversionRequested && (nowMs - g_lastRequestMs) >= kConversionMs) {
    g_conversionRequested = false;
    g_lastReadMs = nowMs;
    const float c = g_sensor.getTempCByIndex(0);
    g_latest.lastUpdateMs = nowMs;
    if (c == DEVICE_DISCONNECTED_C) {
      g_latest.valid = false;
      g_latest.celsius = NAN;
      g_latest.status = "disconnected";
      error_handler::record(error_handler::Severity::Warning, "sensor_error", "DS18B20 disconnected");
      return;
    }
    if (c < 20.0f || c > 45.0f) {
      g_latest.valid = false;
      g_latest.celsius = NAN;
      g_latest.status = "out_of_range";
      error_handler::record(error_handler::Severity::Warning, "sensor_error", "DS18B20 out of plausible range");
      return;
    }
    g_latest.valid = true;
    g_latest.celsius = c;
    g_latest.status = "ok";
  }
}

TemperatureReading latest() { return g_latest; }

} // namespace temperature_acquisition
