#pragma once

#include <Arduino.h>

namespace serial_debug {

void begin(unsigned long baud);
void banner(const char* deviceId, const char* firmwareVersion);
void logf(const char* level, const char* fmt, ...);
void logKV(const char* level, const char* key, const char* value);

} // namespace serial_debug
