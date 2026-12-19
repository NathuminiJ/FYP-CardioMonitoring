#include "sd_buffer.hpp"

#include <SD.h>
#include <SPI.h>

#include <ArduinoJson.h>

#include <cstdio>
#include <ctime>

#include "config_compat.hpp"
#include "error_handler.hpp"
#include "pin_map_compat.hpp"
#include "serial_debug.hpp"

namespace sd_buffer {
namespace {
bool g_ready = false;

String bufferPath(uint16_t index) {
  char path[80];
  snprintf(path, sizeof(path), "%s/buffer_%06u.jsonl", config::SD_BUFFER_DIR, static_cast<unsigned>(index));
  return String(path);
}

bool ensureDir() {
  if (!config::SD_BUFFER_ENABLED || !pins::SD_CARD_PRESENT) return false;
  if (SD.exists(config::SD_BUFFER_DIR)) return true;
  return SD.mkdir(config::SD_BUFFER_DIR);
}

uint16_t activeFileIndex() {
  for (uint16_t i = 1; i < 1000; ++i) {
    File file = SD.open(bufferPath(i), FILE_READ);
    if (!file) return i;
    const bool hasRoom = file.size() < config::SD_MAX_FILE_BYTES;
    file.close();
    if (hasRoom) return i;
  }
  return 0;
}

uint32_t countLines(File& file) {
  uint32_t count = 0;
  while (file.available()) {
    String line = file.readStringUntil('\n');
    if (line.length() > 0) ++count;
  }
  return count;
}
} // namespace

void begin() {
  if (!config::SD_BUFFER_ENABLED || !pins::SD_CARD_PRESENT) {
    serial_debug::logf("INFO", "SD buffer disabled by local configuration");
    return;
  }
  SPI.begin(pins::SD_SPI_SCK_PIN, pins::SD_SPI_MISO_PIN, pins::SD_SPI_MOSI_PIN, pins::SD_SPI_CS_PIN);
  if (!SD.begin(pins::SD_SPI_CS_PIN)) {
    error_handler::record(error_handler::Severity::Warning, "sd_error", "SD.begin failed; buffering disabled");
    return;
  }
  g_ready = ensureDir();
  if (!g_ready) {
    error_handler::record(error_handler::Severity::Warning, "sd_error", "SD buffer directory unavailable");
    return;
  }
  serial_debug::logf("INFO", "SD buffer ready dir=%s", config::SD_BUFFER_DIR);
}

bool available() { return g_ready; }

bool store(const String& topic, const String& payload, const char* reason) {
  if (!g_ready) return false;
  const uint16_t index = activeFileIndex();
  if (index == 0) {
    error_handler::record(error_handler::Severity::Warning, "sd_error", "No buffer file with free space");
    return false;
  }
  File file = SD.open(bufferPath(index), FILE_APPEND);
  if (!file) {
    error_handler::record(error_handler::Severity::Warning, "sd_error", "Could not open buffer file for append");
    return false;
  }
  JsonDocument doc(512 + payload.length());
  doc["topic"] = topic;
  doc["payload"] = payload;
  doc["queued_at_ms"] = static_cast<uint64_t>(time(nullptr)) * 1000ULL + millis() % 1000ULL;
  doc["reason"] = reason;
  String line;
  serializeJson(doc, line);
  line += '\n';
  const size_t written = file.print(line);
  file.close();
  if (written != line.length()) {
    error_handler::record(error_handler::Severity::Warning, "sd_error", "Short write to SD buffer");
    return false;
  }
  return true;
}

uint32_t pendingCount() {
  if (!g_ready) return 0;
  uint32_t total = 0;
  for (uint16_t i = 1; i < 1000; ++i) {
    File file = SD.open(bufferPath(i), FILE_READ);
    if (!file) break;
    total += countLines(file);
    file.close();
  }
  return total;
}

uint32_t replayBatch(PublishFn publish, uint8_t maxMessages) {
  if (!g_ready || publish == nullptr || maxMessages == 0) return 0;
  uint32_t acked = 0;
  for (uint16_t i = 1; i < 1000 && acked < maxMessages; ++i) {
    const String source = bufferPath(i);
    File file = SD.open(source, FILE_READ);
    if (!file) break;
    const String temp = source + ".replay";
    File out = SD.open(temp, FILE_WRITE);
    if (!out) {
      file.close();
      break;
    }
    uint32_t remaining = 0;
    while (file.available() && acked < maxMessages) {
      String line = file.readStringUntil('\n');
      if (line.length() == 0) continue;
      JsonDocument doc(1024);
      const DeserializationError error = deserializeJson(doc, line);
      if (error) {
        // Keep malformed records rather than silently discarding evidence.
        out.print(line);
        out.print('\n');
        ++remaining;
        continue;
      }
      const String topic = doc["topic"].as<String>();
      const String payload = doc["payload"].as<String>();
      const bool ok = publish(topic, payload, topic.endsWith("/status"));
      if (!ok) {
        out.print(line);
        out.print('\n');
        ++remaining;
      } else {
        ++acked;
      }
    }
    // Copy any lines beyond the batch limit without publishing them yet.
    while (file.available()) {
      String line = file.readStringUntil('\n');
      if (line.length() == 0) continue;
      out.print(line);
      out.print('\n');
      ++remaining;
    }
    file.close();
    out.close();
    SD.remove(source);
    if (remaining > 0) SD.rename(temp, source);
    else SD.remove(temp);
  }
  if (acked > 0) serial_debug::logf("INFO", "SD backfill published=%u", static_cast<unsigned>(acked));
  return acked;
}

} // namespace sd_buffer
