#pragma once

#include <Arduino.h>

namespace error_handler {

enum class Severity : uint8_t { Info = 0, Warning = 1, Error = 2, Critical = 3 };

struct ErrorState {
  uint32_t wifiDisconnects = 0;
  uint32_t mqttDisconnects = 0;
  uint32_t sdErrors = 0;
  uint32_t sensorErrors = 0;
  uint32_t publishFailures = 0;
  char lastError[96] = {0};
  uint32_t lastErrorMs = 0;
};

void record(Severity severity, const char* code, const char* detail = nullptr);
const ErrorState& state();
const char* severityName(Severity severity);
String lastErrorCode();

} // namespace error_handler
