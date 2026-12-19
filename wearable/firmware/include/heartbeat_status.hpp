#pragma once

#include <Arduino.h>

namespace heartbeat_status {

void begin();
void tick(uint32_t nowMs, float batteryPercent);
void publishOnline(float batteryPercent);
void publishOffline(float batteryPercent);

} // namespace heartbeat_status
