#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>

namespace signal_quality {

struct EcgQuality {
  bool leadOff = false;
  bool saturated = false;
  bool flatline = false;
  bool motionSuspected = false;
  bool valid = false;
  float sqi = 0.0f; // heuristic 0..1 (NOT clinically validated)
  const char* label = "unknown"; // good/acceptable/poor/unusable/unknown
};

EcgQuality assessEcgWindow(const int16_t* samples, size_t count, bool leadOff,
                           float movementMilliG);
void ecgQualityToJson(const EcgQuality& q, JsonObject out);
const char* activityClass(float movementMilliG, bool sensorOk);
const char* max30102Quality(bool sensorOk, bool fingerDetected, bool warmup, bool valid);

} // namespace signal_quality
