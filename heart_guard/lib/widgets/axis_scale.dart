import 'dart:math' as math;

/// A y-axis range with round tick spacing (1, 2, 2.5 or 5 × 10^n) and headroom above the
/// largest value, so axis labels read 0, 0.5, 1.0, … rather than arbitrary fractions.
class AxisScale {
  const AxisScale._(this.interval, this.max, this.decimals);

  factory AxisScale.forMaximum(double value, {int targetTicks = 4}) {
    if (!value.isFinite || value <= 0) {
      return const AxisScale._(1, 1, 0);
    }
    final raw = value / targetTicks;
    final exponent = (math.log(raw) / math.ln10).floor();
    final magnitude = math.pow(10, exponent).toDouble();
    final fraction = raw / magnitude;
    final double nice;
    final int decimals;
    if (fraction <= 1) {
      (nice, decimals) = (1, -exponent);
    } else if (fraction <= 2) {
      (nice, decimals) = (2, -exponent);
    } else if (fraction <= 2.5) {
      (nice, decimals) = (2.5, 1 - exponent);
    } else if (fraction <= 5) {
      (nice, decimals) = (5, -exponent);
    } else {
      (nice, decimals) = (10, -exponent - 1);
    }
    final interval = nice * magnitude;
    return AxisScale._(
      interval,
      interval * ((value / interval).floor() + 1),
      math.max(0, decimals),
    );
  }

  final double interval;
  final double max;
  final int decimals;

  String format(double tick) => tick.toStringAsFixed(decimals);
}
