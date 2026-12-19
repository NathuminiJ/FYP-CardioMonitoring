#include "wifi_connect.hpp"

#include <WiFi.h>

#include <cstring>

#include "config_compat.hpp"
#include "error_handler.hpp"
#include "serial_debug.hpp"

namespace wifi_connect {
namespace {
constexpr uint32_t kConnectTimeoutMs = 15000;
uint32_t g_lastAttemptMs = 0;
bool g_attempted = false;

bool hasPlaceholder(const char* value) {
  return value == nullptr || value[0] == '\0' || strcmp(value, "YOUR_WIFI_SSID") == 0
      || strcmp(value, "YOUR_WIFI_PASSWORD") == 0;
}
} // namespace

void begin() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  g_attempted = true;
  g_lastAttemptMs = millis();

  if (hasPlaceholder(config::WIFI_SSID) || hasPlaceholder(config::WIFI_PASSWORD)) {
    error_handler::record(error_handler::Severity::Warning, "wifi_unconfigured",
                          "Placeholder Wi-Fi credentials; MQTT will stay offline");
    serial_debug::logf("WARN", "Wi-Fi credentials are placeholders; create local cardiomon_config.h before hardware use");
    return;
  }

  serial_debug::logKV("INFO", "wifi_ssid", config::WIFI_SSID);
  WiFi.begin(config::WIFI_SSID, config::WIFI_PASSWORD);
  const uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - start) < kConnectTimeoutMs) {
    delay(250);
  }
  if (WiFi.status() == WL_CONNECTED) {
    serial_debug::logf("INFO", "Wi-Fi connected");
  } else {
    error_handler::record(error_handler::Severity::Warning, "wifi_connect_timeout",
                          "Wi-Fi connect timed out; retry loop continues");
  }
}

bool connected() { return WiFi.status() == WL_CONNECTED; }

void maintain(uint32_t nowMs) {
  if (!g_attempted || connected()) return;
  if ((nowMs - g_lastAttemptMs) < kConnectTimeoutMs) return;
  g_lastAttemptMs = nowMs;
  if (hasPlaceholder(config::WIFI_SSID) || hasPlaceholder(config::WIFI_PASSWORD)) return;
  serial_debug::logf("INFO", "Wi-Fi reconnect attempt");
  WiFi.reconnect();
  error_handler::record(error_handler::Severity::Info, "wifi_reconnect", nullptr);
}

const char* status() {
  if (!g_attempted) return "not_started";
  return connected() ? "connected" : "disconnected";
}

} // namespace wifi_connect
