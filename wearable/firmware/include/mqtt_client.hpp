#pragma once

#include <Arduino.h>

namespace mqtt_client {

struct VitalsInput {
  uint32_t measuredAtMs = 0;
  uint32_t uptimeMs = 0;
  bool heartRateValid = false;
  float heartRateBpm = NAN;
  bool spo2Valid = false;
  float spo2Percent = NAN;
  bool temperatureValid = false;
  float temperatureC = NAN;
  bool movementValid = false;
  float movementMilliG = NAN;
  const char* activityClass = "unknown";
  const char* signalQualityClass = "poor";
  bool heartRateSensorOk = false;
  bool spo2SensorOk = false;
  bool temperatureSensorOk = false;
  bool movementSensorOk = false;
  float batteryPercent = NAN;
};

struct EcgInput {
  uint32_t t0Ms = 0;
  uint16_t fsHz = 100;
  uint16_t nSamples = 0;
  const int16_t* samples = nullptr;
  const char* qualityClass = "unknown";
  bool qualityValid = false;
  float sqi = 0.0f;
  bool leadOff = false;
};

void begin();
bool connected();
void maintain(uint32_t nowMs);

// Returns true only when PubSubClient accepted the QoS 1 packet for delivery.
bool publishRaw(const String& topic, const String& payload, bool retained);
bool publishVitals(const VitalsInput& input);
bool publishEcg(const EcgInput& input);
bool publishHeartbeat(uint32_t uptimeMs);
bool publishStatus(const char* state, const char* reason, float batteryPercent, bool retained);
uint32_t publishFailures();

} // namespace mqtt_client
