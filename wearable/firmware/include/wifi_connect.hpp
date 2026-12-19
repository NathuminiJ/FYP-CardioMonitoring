#pragma once

#include <Arduino.h>

namespace wifi_connect {

void begin();
bool connected();
void maintain(uint32_t nowMs);
const char* status();

} // namespace wifi_connect
