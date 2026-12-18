import 'package:flutter_test/flutter_test.dart';
import 'package:heart_guard/widgets/axis_scale.dart';

void main() {
  test('uses round ticks with headroom for sub-millisecond latencies', () {
    final scale = AxisScale.forMaximum(0.209);

    expect(scale.interval, closeTo(0.1, 1e-12));
    expect(scale.max, closeTo(0.3, 1e-12));
    expect(scale.format(scale.max), '0.3');
  });

  test('uses round ticks with headroom for millisecond latencies', () {
    final scale = AxisScale.forMaximum(1.534);

    expect(scale.interval, closeTo(0.5, 1e-12));
    expect(scale.max, closeTo(2.0, 1e-12));
    expect(scale.format(1), '1.0');
  });

  test('keeps headroom when the maximum is an exact tick', () {
    final scale = AxisScale.forMaximum(10);

    expect(scale.interval, closeTo(2.5, 1e-12));
    expect(scale.max, closeTo(12.5, 1e-12));
    expect(scale.format(2.5), '2.5');
  });

  test('falls back to a unit axis for zero or invalid values', () {
    for (final value in [0.0, -1.0, double.nan, double.infinity]) {
      final scale = AxisScale.forMaximum(value);
      expect(scale.max, 1);
      expect(scale.interval, 1);
    }
  });
}
