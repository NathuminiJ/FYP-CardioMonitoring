#include "heartbeat_status.hpp"

#include "config_compat.hpp"
#include "mqtt_client.hpp"

namespace heartbeat_status {
namespace {
uint32_t g_lastHeartbeatMs = 0;
uint32_t g_lastStatusMs = 0;
} // namespace

void begin() {
  g_lastHeartbeatMs = 0;
  g_lastStatusMs = 0;
}

void tick(uint32_t nowMs, float batteryPercent) {
  if (!mqtt_client::connected()) return;
  if ((nowMs - g_lastHeartbeatMs) >= config::HEARTBEAT_INTERVAL_MS) {
    g_lastHeartbeatMs = nowMs;
    mqtt_client::publishHeartbeat(nowMs);
  }
  if ((nowMs - g_lastStatusMs) >= config::STATUS_INTERVAL_MS) {
    g_lastStatusMs = nowMs;
    publishOnline(batteryPercent);
  }
}

void publishOnline(float batteryPercent) {
  mqtt_client::publishStatus("online", "connected", batteryPercent, true);
}

void publishOffline(float batteryPercent) {
  mqtt_client::publishStatus("offline", "graceful_shutdown", batteryPercent, true);
}

} // namespace heartbeat_status
