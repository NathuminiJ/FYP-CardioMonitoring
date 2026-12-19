#pragma once

#include <Arduino.h>

namespace max30102_acquisition {

struct Max30102Reading {
  bool sensorOk = false;
  bool fingerDetected = false;
  bool warmup = true;
  bool hrValid = false;
  bool spo2Valid = false;
  float heartRateBpm = NAN;
  float spo2Percent = NAN;
  float ir = 0.0f;
  float red = 0.0f;
  uint32_t lastUpdateMs = 0;
  const char* status = "not_initialized"; // ok/no_contact/warming_up/invalid/sensor_error
  const char* note = "experimental_unvalidated";
};

void begin();
void tick(uint32_t nowMs);
Max30102Reading latest();

} // namespace max30102_acquisition
