#include "serial_debug.hpp"

#include <stdarg.h>

namespace serial_debug {

void begin(unsigned long baud) {
  Serial.begin(baud);
  // Do not block forever; allows headless boot when no USB CDC/monitor attached.
  const uint32_t start = millis();
  while (!Serial && (millis() - start) < 2000) {
    delay(10);
  }
}

void banner(const char* deviceId, const char* firmwareVersion) {
  Serial.println();
  Serial.println("========================================");
  Serial.println("CardioMon firmware (research prototype)");
  Serial.print("device_id="); Serial.println(deviceId);
  Serial.print("firmware="); Serial.println(firmwareVersion);
  Serial.println("NOT a medical device. No clinical claims.");
  Serial.println("========================================");
}

void logf(const char* level, const char* fmt, ...) {
  char buf[256];
  va_list args;
  va_start(args, fmt);
  vsnprintf(buf, sizeof(buf), fmt, args);
  va_end(args);
  Serial.print("["); Serial.print(level); Serial.print("] ");
  Serial.print(millis());
  Serial.print("ms ");
  Serial.println(buf);
}

void logKV(const char* level, const char* key, const char* value) {
  Serial.print("["); Serial.print(level); Serial.print("] ");
  Serial.print(millis());
  Serial.print("ms ");
  Serial.print(key);
  Serial.print("=");
  Serial.println(value);
}

} // namespace serial_debug
