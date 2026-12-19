#pragma once

#include <Arduino.h>

// Compile-only fallbacks. A real build MUST copy cardiomon_pin_map.h.example -> cardiomon_pin_map.h.
#if __has_include("cardiomon_pin_map.h")
#include "cardiomon_pin_map.h"
#else
namespace pins {
constexpr int ECG_ANALOG_PIN = 34;
constexpr int ECG_LO_PLUS_PIN = 32;
constexpr int ECG_LO_MINUS_PIN = 33;
constexpr bool ECG_LEAD_OFF_ACTIVE_HIGH = true;
constexpr int I2C_SDA_PIN = 21;
constexpr int I2C_SCL_PIN = 22;
constexpr uint32_t I2C_FREQ_HZ = 100000;
constexpr uint8_t MAX30102_I2C_ADDR = 0x57;
constexpr uint8_t MPU6050_I2C_ADDR = 0x68;
constexpr int MAX30102_INT_PIN = -1;
constexpr int DS18B20_PIN = 4;
constexpr int SD_SPI_SCK_PIN = 18;
constexpr int SD_SPI_MISO_PIN = 19;
constexpr int SD_SPI_MOSI_PIN = 23;
constexpr int SD_SPI_CS_PIN = 5;
constexpr bool SD_CARD_PRESENT = true;
constexpr int BATTERY_ADC_PIN = 35;
constexpr int STATUS_LED_PIN = 2;
} // namespace pins
#endif
