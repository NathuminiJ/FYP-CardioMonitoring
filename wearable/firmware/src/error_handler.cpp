#include "error_handler.hpp"

#include <cstring>

#include "serial_debug.hpp"

namespace error_handler {
namespace {
ErrorState g_state;
char g_lastCode[32] = {0};
}

void record(Severity severity, const char* code, const char* detail) {
  g_state.lastErrorMs = millis();
  strncpy(g_state.lastError, detail ? detail : code, sizeof(g_state.lastError) - 1);
  g_state.lastError[sizeof(g_state.lastError) - 1] = '\0';
  strncpy(g_lastCode, code ? code : "unknown", sizeof(g_lastCode) - 1);
  g_lastCode[sizeof(g_lastCode) - 1] = '\0';

  if (strcmp(code, "wifi_disconnect") == 0) g_state.wifiDisconnects++;
  if (strcmp(code, "mqtt_disconnect") == 0) g_state.mqttDisconnects++;
  if (strcmp(code, "sd_error") == 0) g_state.sdErrors++;
  if (strcmp(code, "sensor_error") == 0) g_state.sensorErrors++;
  if (strcmp(code, "publish_failed") == 0) g_state.publishFailures++;

  serial_debug::logf(severityName(severity), "%s%s%s", code, detail ? ": " : "", detail ? detail : "");
}

const ErrorState& state() { return g_state; }

const char* severityName(Severity severity) {
  switch (severity) {
    case Severity::Info: return "INFO";
    case Severity::Warning: return "WARN";
    case Severity::Error: return "ERROR";
    case Severity::Critical: return "CRITICAL";
  }
  return "INFO";
}

String lastErrorCode() { return String(g_lastCode); }

} // namespace error_handler
