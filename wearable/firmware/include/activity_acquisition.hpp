#pragma once

#include <Arduino.h>

namespace activity_acquisition {

struct ActivityReading {
  bool sensorOk = false;
  bool valid = false;
  float accelXg = NAN;
  float accelYg = NAN;
  float accelZg = NAN;
  float gyroX_dps = NAN;
  float gyroY_dps = NAN;
  float gyroZ_dps = NAN;
  float movementMilliG = NAN; // simple magnitude delta metric for motion context
  const char* activityClass = "unknown"; // stationary/moving/high_motion/unknown
  uint32_t lastUpdateMs = 0;
  const char* status = "not_initialized";
};

void begin();
void tick(uint32_t nowMs);
ActivityReading latest();

} // namespace activity_acquisition
