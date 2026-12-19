#pragma once

#include <Arduino.h>

namespace sd_buffer {

using PublishFn = bool (*)(const String& topic, const String& payload, bool retained);

void begin();
bool available();
bool store(const String& topic, const String& payload, const char* reason);
uint32_t pendingCount();
uint32_t replayBatch(PublishFn publish, uint8_t maxMessages);

} // namespace sd_buffer
