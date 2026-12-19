#pragma once

#include <Arduino.h>

// Centralised fallback values allow compile-only checks without local cardiomon_config.h.
// A real build MUST copy cardiomon_config.h.example -> include/cardiomon_config.h and set local values.
#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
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
constexpr uint32_t TEMP_READ_INTERVAL_MS = 5000;
constexpr uint32_t MAX30102_POLL_INTERVAL_MS = 20;
constexpr uint32_t MPU_POLL_INTERVAL_MS = 50;
constexpr bool SD_BUFFER_ENABLED = true;
constexpr const char* SD_BUFFER_DIR = "/cm_buf";
constexpr uint32_t SD_MAX_FILE_BYTES = 512 * 1024;
constexpr uint32_t SD_MIN_FREE_BYTES = 2 * 1024 * 1024;
constexpr uint16_t BACKFILL_BATCH_MAX = 5;
constexpr uint32_t BACKFILL_INTERVAL_MS = 500;
constexpr int ADC_BITS = 12;
constexpr int ADC_MAX = 4095;
constexpr float ADC_VREF_MV = 3300.0f;
constexpr uint8_t ECG_FLATLINE_MIN_DELTA = 2;
constexpr uint16_t ECG_LEAD_OFF_DEBOUNCE_MS = 100;
constexpr bool BATTERY_MONITOR_ENABLED = false;
constexpr float BATTERY_R1_OHMS = 100000.0f;
constexpr float BATTERY_R2_OHMS = 100000.0f;
constexpr float BATTERY_FULL_V = 4.20f;
constexpr float BATTERY_EMPTY_V = 3.30f;
constexpr bool SERIAL_DEBUG_ENABLED = true;
constexpr uint32_t SERIAL_BAUD = 115200;
constexpr bool LOG_SENSOR_VALUES = false;
} // namespace config
#endif
