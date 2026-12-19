#include "activity_acquisition.hpp"

#include <Wire.h>
#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <math.h>

#include "error_handler.hpp"
#include "serial_debug.hpp"
#include "signal_quality.hpp"

#if __has_include("cardiomon_config.h")
#include "cardiomon_config.h"
#else
namespace config { constexpr uint32_t MPU_POLL_INTERVAL_MS = 50; }
#endif

#if __has_include("cardiomon_pin_map.h")
#include "cardiomon_pin_map.h"
#else
namespace pins { constexpr uint8_t MPU6050_I2C_ADDR = 0x68; constexpr uint32_t I2C_FREQ_HZ = 100000; }
#endif

namespace activity_acquisition {
namespace {
Adafruit_MPU6050 g_mpu;
ActivityReading g_latest;
uint32_t g_lastPollMs = 0;
bool g_hasPrev = false;
float g_prevMagG = 1.0f;
}

void begin() {
  g_latest = ActivityReading{};
  // Wire.begin() is called by MAX30102 module too; safe if already initialized.
  if (!g_mpu.begin(pins::MPU6050_I2C_ADDR, &Wire)) {
    g_latest.sensorOk = false;
    g_latest.valid = false;
    g_latest.status = "sensor_error";
    g_latest.activityClass = "unknown";
    error_handler::record(error_handler::Severity::Error, "sensor_error", "MPU6050 not detected on I2C");
    return;
  }
  g_mpu.setAccelerometerRange(MPU6050_RANGE_4_G);
  g_mpu.setGyroRange(MPU6050_RANGE_500_DEG);
  g_mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  g_latest.sensorOk = true;
  g_latest.status = "ok";
  g_latest.activityClass = "unknown";
  serial_debug::logf("INFO", "MPU6050 init ok (research motion context only, no clinical claim)");
}

void tick(uint32_t nowMs) {
  if (!g_latest.sensorOk) return;
  if ((nowMs - g_lastPollMs) < config::MPU_POLL_INTERVAL_MS) return;
  g_lastPollMs = nowMs;

  sensors_event_t accel, gyro, temp;
  if (!g_mpu.getEvent(&accel, &gyro, &temp)) {
    g_latest.valid = false;
    g_latest.status = "sensor_error";
    g_latest.activityClass = "unknown";
    error_handler::record(error_handler::Severity::Warning, "sensor_error", "MPU6050 read failed");
    return;
  }

  // Adafruit gives accel in m/s^2; convert to g.
  constexpr float kMs2ToG = 1.0f / 9.80665f;
  const float ax = accel.acceleration.x * kMs2ToG;
  const float ay = accel.acceleration.y * kMs2ToG;
  const float az = accel.acceleration.z * kMs2ToG;
  const float magG = sqrtf(ax * ax + ay * ay + az * az);

  // Simple movement index: absolute delta from previous magnitude, in milli-g.
  float deltaMilliG = 0.0f;
  if (g_hasPrev) {
    deltaMilliG = fabsf(magG - g_prevMagG) * 1000.0f;
  } else {
    g_hasPrev = true;
  }
  g_prevMagG = magG;

  // Exponential smoothing to reduce single-sample jitter.
  if (isnan(g_latest.movementMilliG)) g_latest.movementMilliG = deltaMilliG;
  else g_latest.movementMilliG = (0.8f * g_latest.movementMilliG) + (0.2f * deltaMilliG);

  g_latest.accelXg = ax;
  g_latest.accelYg = ay;
  g_latest.accelZg = az;
  // gyro in rad/s -> deg/s
  constexpr float kRadToDeg = 57.2957795f;
  g_latest.gyroX_dps = gyro.gyro.x * kRadToDeg;
  g_latest.gyroY_dps = gyro.gyro.y * kRadToDeg;
  g_latest.gyroZ_dps = gyro.gyro.z * kRadToDeg;
  g_latest.valid = true;
  g_latest.status = "ok";
  g_latest.lastUpdateMs = nowMs;
  g_latest.activityClass = signal_quality::activityClass(g_latest.movementMilliG, true);
}

ActivityReading latest() { return g_latest; }

} // namespace activity_acquisition
