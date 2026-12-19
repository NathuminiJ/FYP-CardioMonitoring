#pragma once

#include <Arduino.h>

namespace device_config {

struct RuntimeConfig {
  const char* deviceId;
  const char* firmwareVersion;
  const char* hardwareRevision;
  uint16_t ecgSampleRateHz;
  uint16_t ecgWindowSeconds;
  uint16_t ecgLivePublishSeconds;
  uint32_t vitalsIntervalMs;
  uint32_t heartbeatIntervalMs;
  uint32_t statusIntervalMs;
};

RuntimeConfig load();
uint32_t bootId();
bool hasValidDeviceId(const char* deviceId);
String makeClientId();
String topicBase();
String topicVitals();
String topicEcg();
String topicHeartbeat();
String topicStatus();
String topicBackfillVitals();
String topicBackfillEcg();

} // namespace device_config
