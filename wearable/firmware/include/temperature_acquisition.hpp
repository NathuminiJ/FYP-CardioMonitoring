#pragma once

#include <Arduino.h>

namespace temperature_acquisition {

struct TemperatureReading {
  bool sensorOk = false;
  bool valid = false;
  float celsius = NAN;
  uint32_t lastUpdateMs = 0;
  const char* status = "not_initialized"; // ok/sensor_error/disconnected/out_of_range
  const char* note = "skin_temperature_not_core_body_temperature";
};

void begin();
void tick(uint32_t nowMs);
TemperatureReading latest();

} // namespace temperature_acquisition
