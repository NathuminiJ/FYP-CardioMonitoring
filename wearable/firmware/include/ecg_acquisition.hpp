#pragma once

#include <Arduino.h>

#include "signal_quality.hpp"

namespace ecg_acquisition {

struct EcgWindow {
  bool ready = false;
  uint32_t t0Ms = 0;            // device uptime ms at first sample in window
  uint32_t windowMs = 0;
  uint16_t fsHz = 0;
  uint16_t nSamples = 0;
  bool leadOff = false;
  bool saturated = false;
  bool flatline = false;
  uint16_t missingSamples = 0;
  int16_t minValue = 0;
  int16_t maxValue = 0;
  signal_quality::EcgQuality quality;
  const int16_t* samples = nullptr; // points to internal buffer (valid until next window finalized)
};

void begin();
void tick(uint32_t nowMs);
bool hasWindow();
EcgWindow takeWindow(float movementMilliG);
uint32_t sampleCount();
uint32_t droppedSamples();

} // namespace ecg_acquisition
