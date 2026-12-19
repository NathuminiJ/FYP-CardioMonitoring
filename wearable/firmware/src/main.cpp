// CardioMon Phase 7 ESP32 firmware entry point (research prototype, not a medical device).
//
// Sensor values are physical-sensor readings from unvalidated modules. ECG is raw
// ADC counts and is NOT accepted by the frozen mV ECG inference path.

#include <Arduino.h>

#include <cmath>
#include <cstring>

#include "activity_acquisition.hpp"
#include "battery_monitor.hpp"
#include "config_compat.hpp"
#include "device_config.hpp"
#include "ecg_acquisition.hpp"
#include "error_handler.hpp"
#include "heartbeat_status.hpp"
#include "max30102_acquisition.hpp"
#include "mqtt_client.hpp"
#include "pin_map_compat.hpp"
#include "sd_buffer.hpp"
#include "serial_debug.hpp"
#include "temperature_acquisition.hpp"
#include "wifi_connect.hpp"

namespace {
mqtt_client::VitalsInput buildVitalsInput(uint32_t nowMs, float batteryPercent, const char* ecgQuality) {
  const auto ppg = max30102_acquisition::latest();
  const auto temp = temperature_acquisition::latest();
  const auto activity = activity_acquisition::latest();

  mqtt_client::VitalsInput input;
  input.measuredAtMs = nowMs;
  input.uptimeMs = nowMs;
  input.heartRateValid = ppg.hrValid && !isnan(ppg.heartRateBpm);
  input.heartRateBpm = ppg.heartRateBpm;
  input.spo2Valid = ppg.spo2Valid && !isnan(ppg.spo2Percent);
  input.spo2Percent = ppg.spo2Percent;
  input.temperatureValid = temp.valid && !isnan(temp.celsius);
  input.temperatureC = temp.celsius;
  input.movementValid = activity.valid && !isnan(activity.movementMilliG);
  input.movementMilliG = activity.movementMilliG;
  input.activityClass = activity.activityClass;
  input.heartRateSensorOk = ppg.sensorOk;
  input.spo2SensorOk = ppg.sensorOk;
  input.temperatureSensorOk = temp.sensorOk;
  input.movementSensorOk = activity.sensorOk;
  input.batteryPercent = batteryPercent;
  input.signalQualityClass = ecgQuality;
  return input;
}
} // namespace

void setup() {
  serial_debug::begin(config::SERIAL_BAUD);
  const auto runtime = device_config::load();
  serial_debug::banner(runtime.deviceId, runtime.firmwareVersion);

  if (pins::STATUS_LED_PIN >= 0) pinMode(pins::STATUS_LED_PIN, OUTPUT);
  wifi_connect::begin();
  mqtt_client::begin();
  sd_buffer::begin();

  max30102_acquisition::begin();
  temperature_acquisition::begin();
  activity_acquisition::begin();
  ecg_acquisition::begin();
  battery_monitor::begin();
  heartbeat_status::begin();

  serial_debug::logf("WARN", "Research prototype: no human connection without electrical isolation and ethics approval");
}

void loop() {
  const uint32_t nowMs = millis();
  static uint32_t lastVitalsMs = 0;
  static uint32_t lastBackfillMs = 0;
  static bool wasConnected = false;
  static const char* ecgQuality = "unknown";

  wifi_connect::maintain(nowMs);
  mqtt_client::maintain(nowMs);

  max30102_acquisition::tick(nowMs);
  temperature_acquisition::tick(nowMs);
  activity_acquisition::tick(nowMs);
  battery_monitor::tick(nowMs);
  ecg_acquisition::tick(nowMs);

  const auto battery = battery_monitor::latest();
  const float batteryPercent = battery.valid ? battery.percent : NAN;

  const bool connected = mqtt_client::connected();
  if (connected && !wasConnected) {
    heartbeat_status::publishOnline(batteryPercent);
  } else if (!connected && wasConnected) {
    mqtt_client::publishStatus("offline", "link_lost", batteryPercent, true);
  }
  wasConnected = connected;

  const auto activity = activity_acquisition::latest();
  if (ecg_acquisition::hasWindow()) {
    const auto window = ecg_acquisition::takeWindow(activity.movementMilliG);
    ecgQuality = window.quality.label;
    if (window.quality.valid) {
      mqtt_client::EcgInput ecg;
      ecg.t0Ms = window.t0Ms;
      ecg.fsHz = window.fsHz;
      ecg.nSamples = window.nSamples;
      ecg.samples = window.samples;
      ecg.qualityClass = window.quality.label;
      ecg.qualityValid = window.quality.valid;
      ecg.sqi = window.quality.sqi;
      ecg.leadOff = window.quality.leadOff;
      mqtt_client::publishEcg(ecg);
    } else {
      error_handler::record(error_handler::Severity::Warning, "ecg_quality_insufficient",
                            "Raw ADC ECG window not published for inference");
    }
  }

  if ((nowMs - lastVitalsMs) >= config::VITALS_INTERVAL_MS) {
    lastVitalsMs = nowMs;
    const auto input = buildVitalsInput(nowMs, batteryPercent, ecgQuality);
    mqtt_client::publishVitals(input);
  }

  heartbeat_status::tick(nowMs, batteryPercent);

  if (connected && (nowMs - lastBackfillMs) >= config::BACKFILL_INTERVAL_MS) {
    lastBackfillMs = nowMs;
    sd_buffer::replayBatch(mqtt_client::publishRaw, config::BACKFILL_BATCH_MAX);
  }

  if (pins::STATUS_LED_PIN >= 0) {
    digitalWrite(pins::STATUS_LED_PIN, connected ? HIGH : LOW);
  }
  delay(10);
}
