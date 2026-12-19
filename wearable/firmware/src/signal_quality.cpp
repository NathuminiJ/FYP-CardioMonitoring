#include "signal_quality.hpp"

#include <math.h>

namespace signal_quality {

EcgQuality assessEcgWindow(const int16_t* samples, size_t count, bool leadOff,
                           float movementMilliG) {
  EcgQuality q;
  q.leadOff = leadOff;
  q.motionSuspected = movementMilliG >= 150.0f; // heuristic only

  if (leadOff || samples == nullptr || count == 0) {
    q.valid = false;
    q.sqi = 0.0f;
    q.label = "unusable";
    return q;
  }

  int16_t minV = samples[0];
  int16_t maxV = samples[0];
  int64_t sum = 0;
  uint16_t railHits = 0;
  for (size_t i = 0; i < count; ++i) {
    const int16_t v = samples[i];
    if (v < minV) minV = v;
    if (v > maxV) maxV = v;
    sum += v;
    if (v <= 2 || v >= 4093) railHits++;
  }
  const float mean = (float)sum / (float)count;
  double var = 0.0;
  for (size_t i = 0; i < count; ++i) {
    const double d = (double)samples[i] - mean;
    var += d * d;
  }
  var /= (double)count;
  const float stddev = sqrtf((float)var);
  const int16_t delta = maxV - minV;

  q.flatline = delta <= 2;
  q.saturated = (railHits > (count / 20)); // >5% rail hits heuristic

  // Heuristic SQI (NOT clinically validated). Penalize flatline, saturation, motion.
  float sqi = 1.0f;
  if (q.flatline) sqi -= 0.8f;
  if (q.saturated) sqi -= 0.4f;
  if (stddev < 2.0f) sqi -= 0.3f;
  if (stddev > 1200.0f) sqi -= 0.2f; // very noisy / clipped / motion
  if (q.motionSuspected) sqi -= 0.15f;
  if (sqi < 0.0f) sqi = 0.0f;
  if (sqi > 1.0f) sqi = 1.0f;
  q.sqi = sqi;

  if (q.flatline || q.saturated) {
    q.label = "unusable";
    q.valid = false;
  } else if (sqi >= 0.8f) {
    q.label = "good";
    q.valid = true;
  } else if (sqi >= 0.5f) {
    q.label = "acceptable";
    q.valid = true;
  } else if (sqi >= 0.2f) {
    q.label = "poor";
    q.valid = false;
  } else {
    q.label = "unusable";
    q.valid = false;
  }

  return q;
}

void ecgQualityToJson(const EcgQuality& q, JsonObject out) {
  out["lead_off"] = q.leadOff;
  out["saturated"] = q.saturated;
  out["flatline"] = q.flatline;
  out["motion_suspected"] = q.motionSuspected;
  out["valid"] = q.valid;
  out["sqi"] = q.sqi;
  out["class"] = q.label;
  out["method"] = "heuristic_v1_adc";
  out["clinical_validated"] = false;
}

const char* activityClass(float movementMilliG, bool sensorOk) {
  if (!sensorOk) return "unknown";
  // Simple research-only thresholds over movement magnitude delta (milli-g).
  if (movementMilliG < 30.0f) return "stationary";
  if (movementMilliG < 150.0f) return "moving";
  return "high_motion";
}

const char* max30102Quality(bool sensorOk, bool fingerDetected, bool warmup, bool valid) {
  if (!sensorOk) return "sensor_error";
  if (!fingerDetected) return "no_contact";
  if (warmup) return "warming_up";
  if (!valid) return "invalid";
  return "ok";
}

} // namespace signal_quality
