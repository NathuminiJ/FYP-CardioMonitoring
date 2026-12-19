#include "device_config.hpp"

#include <Preferences.h>
#include <esp_system.h>

#include <cstring>

#include "error_handler.hpp"
#include "serial_debug.hpp"

#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
// Fallback defaults allow static analysis/compile checks when local cardiomon_config.h is absent.
// Real deployments MUST copy cardiomon_config.h.example to cardiomon_config.h.
namespace config {
constexpr const char* WIFI_SSID = "YOUR_WIFI_SSID";
constexpr const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
constexpr const char* MQTT_HOST = "127.0.0.1";
constexpr uint16_t MQTT_PORT = 1883;
constexpr const char* MQTT_USERNAME = "";
constexpr const char* MQTT_PASSWORD = "";
constexpr bool MQTT_USE_TLS = false;
constexpr const char* MQTT_TLS_CA_CERT = "";
constexpr const char* MQTT_CLIENT_ID_PREFIX = "cm-";
constexpr const char* DEVICE_ID = "cm-esp32-000001";
constexpr const char* FIRMWARE_VERSION = "0.1.0";
constexpr const char* HARDWARE_REVISION = "breadboard-r1-proposed";
constexpr uint16_t ECG_SAMPLE_RATE_HZ = 100;
constexpr uint16_t ECG_WINDOW_SECONDS = 10;
constexpr uint16_t ECG_LIVE_PUBLISH_SECONDS = 1;
constexpr uint32_t VITALS_INTERVAL_MS = 5000;
constexpr uint32_t HEARTBEAT_INTERVAL_MS = 30000;
constexpr uint32_t STATUS_INTERVAL_MS = 60000;
} // namespace config
#endif

namespace device_config {
namespace {
RuntimeConfig g_cfg{
    config::DEVICE_ID,
    config::FIRMWARE_VERSION,
    config::HARDWARE_REVISION,
    config::ECG_SAMPLE_RATE_HZ,
    config::ECG_WINDOW_SECONDS,
    config::ECG_LIVE_PUBLISH_SECONDS,
    config::VITALS_INTERVAL_MS,
    config::HEARTBEAT_INTERVAL_MS,
    config::STATUS_INTERVAL_MS,
};
bool g_loaded = false;
}

RuntimeConfig load() {
  if (g_loaded) return g_cfg;
  g_loaded = true;
  if (!hasValidDeviceId(g_cfg.deviceId)) {
    error_handler::record(error_handler::Severity::Error, "config_invalid_device_id",
                          "DEVICE_ID must match ^cm-(esp32|sim)-[0-9a-f]{6}$");
  }
  if (g_cfg.ecgSampleRateHz < 50 || g_cfg.ecgSampleRateHz > 500) {
    error_handler::record(error_handler::Severity::Warning, "config_ecg_rate_unusual",
                          "ECG sample rate outside expected prototype range");
  }
  serial_debug::logKV("INFO", "device_id", g_cfg.deviceId);
  serial_debug::logKV("INFO", "firmware", g_cfg.firmwareVersion);
  return g_cfg;
}

uint32_t bootId() {
  static uint32_t cached = 0;
  if (cached != 0) return cached;
  Preferences prefs;
  if (!prefs.begin("cardiomon", false)) {
    error_handler::record(error_handler::Severity::Warning, "boot_id_unavailable",
                          "NVS unavailable; using session-only boot id");
    cached = static_cast<uint32_t>(esp_random() & 0x7FFFFFFF);
    return cached;
  }
  uint32_t value = prefs.getUInt("boot_id", 0);
  value = (value + 1) & 0x7FFFFFFF;
  if (value == 0) value = 1;
  prefs.putUInt("boot_id", value);
  prefs.end();
  cached = value;
  return cached;
}

bool hasValidDeviceId(const char* deviceId) {
  if (deviceId == nullptr) return false;
  const size_t len = strlen(deviceId);
  // cm-esp32-xxxxxx (15 chars) or cm-sim-xxxxxx (13 chars)
  if (!(len == 15 || len == 13)) return false;
  if (strncmp(deviceId, "cm-", 3) != 0) return false;
  const char* mid = deviceId + 3;
  const char* suffix = nullptr;
  if (strncmp(mid, "esp32-", 6) == 0 && len == 15) suffix = deviceId + 9;
  else if (strncmp(mid, "sim-", 4) == 0 && len == 13) suffix = deviceId + 7;
  else return false;
  for (int i = 0; i < 6; ++i) {
    const char c = suffix[i];
    const bool hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
    if (!hex) return false;
  }
  return suffix[6] == '\0';
}

String makeClientId() {
  load();
  // MQTT client ID is the device id by convention; stable and unique per device.
  return String(g_cfg.deviceId);
}

String topicBase() {
  load();
  return String("cardiomon/v1/devices/") + g_cfg.deviceId;
}

String topicVitals() { return topicBase() + "/vitals"; }
String topicEcg() { return topicBase() + "/ecg"; }
String topicHeartbeat() { return topicBase() + "/heartbeat"; }
String topicStatus() { return topicBase() + "/status"; }
String topicBackfillVitals() { return topicBase() + "/backfill/vitals"; }
String topicBackfillEcg() { return topicBase() + "/backfill/ecg"; }

} // namespace device_config
