#define MQTT_MAX_PACKET_SIZE 4096

#include "mqtt_client.hpp"

#include <PubSubClient.h>
#include <WiFi.h>

#include <ArduinoJson.h>

#include <cmath>
#include <cstring>
#include <ctime>

#include "config_compat.hpp"
#include "device_config.hpp"
#include "error_handler.hpp"
#include "sd_buffer.hpp"
#include "serial_debug.hpp"

namespace mqtt_client {
namespace {
WiFiClient g_wifiClient;
PubSubClient g_client(g_wifiClient);
uint32_t g_vitalsSeq = 0;
uint32_t g_ecgSeq = 0;
uint32_t g_heartbeatSeq = 0;
uint32_t g_statusSeq = 0;
uint32_t g_failures = 0;
uint32_t g_lastReconnectMs = 0;

uint64_t epochMs() {
  return static_cast<uint64_t>(time(nullptr)) * 1000ULL + (millis() % 1000ULL);
}

void addMeasurement(JsonObject root, const char* key, bool valid, float value, const char* unit,
                    const char* method, const char* missingReason) {
  JsonObject measurement = root[key].to<JsonObject>();
  if (valid && !isnan(value)) {
    measurement["value"] = value;
    measurement["unit"] = unit;
    measurement["method"] = method;
  } else {
    measurement["value"] = nullptr;
    measurement["unit"] = unit;
    measurement["method"] = method;
    measurement["missing_reason"] = missingReason;
  }
}

bool publishDocument(const String& topic, JsonDocument& doc, bool retained) {
  String payload;
  serializeJson(doc, payload);
  if (publishRaw(topic, payload, retained)) return true;
  // Preserve the exact payload for later backfill; the backend deduplicates identities.
  sd_buffer::store(topic, payload, "mqtt_unavailable");
  return false;
}
} // namespace

void begin() {
  device_config::load();
  g_client.setServer(config::MQTT_HOST, config::MQTT_PORT);
  g_client.setBufferSize(MQTT_MAX_PACKET_SIZE);
  g_client.setKeepAlive(60);
  serial_debug::logKV("INFO", "mqtt_host", config::MQTT_HOST);
  serial_debug::logf("INFO", "MQTT publish QoS 0 (PubSubClient limitation); identity dedupe is backend-side");
}

bool connected() { return g_client.connected(); }

void maintain(uint32_t nowMs) {
  if (g_client.connected()) {
    g_client.loop();
    return;
  }
  if (WiFi.status() != WL_CONNECTED) return;
  if ((nowMs - g_lastReconnectMs) < 3000) return;
  g_lastReconnectMs = nowMs;

  const String clientId = device_config::makeClientId();
  const String willTopic = device_config::topicStatus();
  String willPayload;
  {
    JsonDocument doc;
    doc["schema"] = "cardiomon.status.v1";
    doc["device_id"] = config::DEVICE_ID;
    doc["boot_id"] = device_config::bootId();
    doc["seq"] = 0;
    doc["state"] = "offline";
    doc["reason"] = "last_will";
    doc["firmware_version"] = config::FIRMWARE_VERSION;
    serializeJson(doc, willPayload);
  }
  // PubSubClient 2.8 registers the last will through connect(); QoS 0, retained.
  const bool ok = config::MQTT_USERNAME[0] != '\0'
      ? g_client.connect(clientId.c_str(), config::MQTT_USERNAME, config::MQTT_PASSWORD,
                         willTopic.c_str(), 0, true, willPayload.c_str())
      : g_client.connect(clientId.c_str(), willTopic.c_str(), 0, true, willPayload.c_str());
  if (ok) {
    serial_debug::logf("INFO", "MQTT connected; retained LWT registered");
  } else {
    g_failures++;
    error_handler::record(error_handler::Severity::Warning, "mqtt_disconnect", "MQTT reconnect failed");
  }
}

bool publishRaw(const String& topic, const String& payload, bool retained) {
  if (!g_client.connected()) return false;
  const bool ok = g_client.publish(topic.c_str(), payload.c_str(), retained);
  if (!ok) {
    g_failures++;
    error_handler::record(error_handler::Severity::Warning, "publish_failed", topic.c_str());
  }
  return ok;
}

bool publishVitals(const VitalsInput& input) {
  JsonDocument doc;
  doc["schema"] = "cardiomon.vitals.v1";
  doc["device_id"] = config::DEVICE_ID;
  doc["boot_id"] = device_config::bootId();
  doc["seq"] = ++g_vitalsSeq;
  doc["window_start_ms"] = static_cast<uint64_t>(epochMs()) - (input.measuredAtMs > 0 ? 5000 : 0);
  doc["window_s"] = 5;
  doc["time_source"] = "device_clock_unix_ms";
  doc["uptime_ms"] = input.uptimeMs;

  addMeasurement(doc.as<JsonObject>(), "heart_rate", input.heartRateValid, input.heartRateBpm, "bpm",
                 "MAX30102_experimental", "no_contact_or_invalid");
  addMeasurement(doc.as<JsonObject>(), "pulse_rate", input.heartRateValid, input.heartRateBpm, "bpm",
                 "MAX30102_experimental", "no_contact_or_invalid");
  addMeasurement(doc.as<JsonObject>(), "spo2", input.spo2Valid, input.spo2Percent, "percent",
                 "MAX30102_experimental", "no_contact_or_invalid");
  addMeasurement(doc.as<JsonObject>(), "skin_temperature", input.temperatureValid, input.temperatureC, "degC",
                 "DS18B20_skin", "sensor_disconnected_or_out_of_range");

  JsonObject activity = doc["activity"].to<JsonObject>();
  activity["class"] = input.activityClass;
  addMeasurement(activity, "movement_index", input.movementValid, input.movementMilliG, "milli_g",
                 "MPU6050_heuristic", "sensor_unavailable");
  activity["posture"] = "unknown";
  activity["method"] = "research_heuristic_v1";

  JsonObject quality = doc["signal_quality"].to<JsonObject>();
  quality["class"] = input.signalQualityClass;
  if (isnan(input.batteryPercent)) {
    quality["battery_percent"] = nullptr;
  } else {
    quality["battery_percent"] = input.batteryPercent;
  }
  JsonObject availability = quality["sensor_availability"].to<JsonObject>();
  availability["heart_rate"] = input.heartRateSensorOk;
  availability["spo2"] = input.spo2SensorOk;
  availability["skin_temperature"] = input.temperatureSensorOk;
  availability["movement_index"] = input.movementSensorOk;
  quality["label"] = "RESEARCH_PROTOTYPE_UNVALIDATED";
  doc["data_origin"] = "physical_sensor";
  doc["delivery_mode"] = "live";
  doc["firmware_version"] = config::FIRMWARE_VERSION;
  doc["label"] = "RESEARCH_PROTOTYPE_UNVALIDATED";
  return publishDocument(device_config::topicVitals(), doc, false);
}

bool publishEcg(const EcgInput& input) {
  if (input.samples == nullptr || input.nSamples == 0) return false;
  JsonDocument doc;
  doc["schema"] = "cardiomon.ecg.v1";
  doc["device_id"] = config::DEVICE_ID;
  doc["boot_id"] = device_config::bootId();
  doc["seq"] = ++g_ecgSeq;
  doc["t0_ms"] = static_cast<uint64_t>(epochMs()) - input.t0Ms;
  doc["fs_hz"] = input.fsHz;
  doc["n_samples"] = input.nSamples;
  JsonArray samples = doc["samples"].to<JsonArray>();
  for (uint16_t i = 0; i < input.nSamples; ++i) samples.add(input.samples[i]);
  doc["lead"] = "II";
  doc["primary_lead"] = "II";
  doc["unit"] = "adc_counts";
  JsonObject quality = doc["quality"].to<JsonObject>();
  quality["class"] = input.qualityClass;
  quality["valid"] = input.qualityValid;
  quality["sqi"] = input.sqi;
  quality["lead_off"] = input.leadOff;
  quality["method"] = "heuristic_v1_adc";
  quality["clinical_validated"] = false;
  doc["data_origin"] = "physical_sensor";
  doc["delivery_mode"] = "live";
  doc["firmware_version"] = config::FIRMWARE_VERSION;
  doc["label"] = "RAW_ADC_NOT_INFERENCE_INPUT";
  return publishDocument(device_config::topicEcg(), doc, false);
}

bool publishHeartbeat(uint32_t uptimeMs) {
  JsonDocument doc;
  doc["schema"] = "cardiomon.heartbeat.v1";
  doc["device_id"] = config::DEVICE_ID;
  doc["boot_id"] = device_config::bootId();
  doc["seq"] = ++g_heartbeatSeq;
  doc["uptime_ms"] = uptimeMs;
  doc["firmware_version"] = config::FIRMWARE_VERSION;
  doc["data_origin"] = "physical_sensor";
  return publishDocument(device_config::topicHeartbeat(), doc, false);
}

bool publishStatus(const char* state, const char* reason, float batteryPercent, bool retained) {
  JsonDocument doc;
  doc["schema"] = "cardiomon.status.v1";
  doc["device_id"] = config::DEVICE_ID;
  doc["boot_id"] = device_config::bootId();
  doc["seq"] = ++g_statusSeq;
  doc["state"] = state;
  doc["reason"] = reason;
  if (isnan(batteryPercent)) {
    doc["battery_percent"] = nullptr;
  } else {
    doc["battery_percent"] = batteryPercent;
  }
  doc["firmware_version"] = config::FIRMWARE_VERSION;
  doc["data_origin"] = "physical_sensor";
  return publishDocument(device_config::topicStatus(), doc, retained);
}

uint32_t publishFailures() { return g_failures; }

} // namespace mqtt_client
