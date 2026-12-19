#pragma once

#include <Arduino.h>

namespace battery_monitor {

struct BatteryReading {
  bool enabled = false;
  bool valid = false;
  float voltageV = NAN;
  float percent = NAN;
  uint32_t lastUpdateMs = 0;
  const char* status = "disabled";
};

void begin();
void tick(uint32_t nowMs);
BatteryReading latest();

} // namespace battery_monitor
