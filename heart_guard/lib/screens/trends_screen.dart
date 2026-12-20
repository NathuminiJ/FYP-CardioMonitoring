import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/patient_controllers.dart';
import '../ui/theme.dart';

enum _Metric {
  heartRate('Heart rate', 'bpm', 0, Color(0xFFBE123C), Icons.favorite_outline),
  oxygen('Blood oxygen', '%', 1, Color(0xFF0369A1), Icons.water_drop_outlined),
  temperature('Temperature', '°C', 1, Color(0xFFC2410C), Icons.thermostat_outlined),
  weight('Weight', 'kg', 1, HG.teal, Icons.monitor_weight_outlined);

  const _Metric(this.label, this.unit, this.digits, this.color, this.icon);
  final String label;
  final String unit;
  final int digits;
  final Color color;
  final IconData icon;
}

class TrendsScreen extends StatefulWidget {
  const TrendsScreen({super.key});

  @override
  State<TrendsScreen> createState() => _TrendsScreenState();
}

class _TrendsScreenState extends State<TrendsScreen> {
  _Metric _metric = _Metric.heartRate;

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    final readings = [...?data.telemetry]
      ..removeWhere((r) => r.measuredAt == null)
      ..sort((a, b) => a.measuredAt!.compareTo(b.measuredAt!));
    final weights = [...?data.weights]
      ..removeWhere((w) => w.measuredAt == null)
      ..sort((a, b) => a.measuredAt!.compareTo(b.measuredAt!));
    final isWeight = _metric == _Metric.weight;
    final points = <(DateTime, double?)>[
      if (isWeight)
        for (final w in weights) (w.measuredAt!, w.weightKg)
      else
        for (final r in readings)
          (
            r.measuredAt!,
            switch (_metric) {
              _Metric.heartRate => r.heartRate,
              _Metric.oxygen => r.spo2,
              _Metric.temperature => r.temperature,
              _Metric.weight => null,
            },
          ),
    ];
    final error = isWeight ? data.weightsError : data.telemetryError;
    final loading = isWeight ? data.weights == null : data.telemetry == null;
    return RefreshIndicator(
      onRefresh: () => Future.wait([data.loadTelemetry(), data.loadWeights()]),
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          const Text('Choose what to look at', style: TextStyle(fontSize: 15, color: HG.navyMuted)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final m in _Metric.values)
                ChoiceChip(
                  key: Key('trend-${m.name}'),
                  avatar: Icon(m.icon, size: 20, color: _metric == m ? HG.teal : HG.navyMuted),
                  label: Text(m.label, style: const TextStyle(fontSize: 15.5)),
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 10),
                  selected: _metric == m,
                  showCheckmark: false,
                  onSelected: (_) => setState(() => _metric = m),
                ),
            ],
          ),
          const SizedBox(height: 16),
          if (error != null)
            ErrorPanel(
              '${_metric.label} history could not be loaded: $error',
              onRetry: isWeight ? data.loadWeights : data.loadTelemetry,
            )
          else if (loading)
            const Padding(
              padding: EdgeInsets.all(24),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (points.isEmpty)
            EmptyPanel(
              isWeight
                  ? 'No weight entries yet. Use "Record my weight" on the Home or Report page.'
                  : 'No readings have been received from your wearable yet.',
              icon: isWeight ? Icons.monitor_weight_outlined : Icons.sensors_off,
            )
          else ...[
            _Summary(metric: _metric, points: points),
            const SizedBox(height: 12),
            TrendChart(
              key: Key('chart-${_metric.name}'),
              title: _metric.label,
              unit: _metric.unit,
              color: _metric.color,
              digits: _metric.digits,
              showDots: isWeight,
              dateAxis: isWeight,
              points: points,
            ),
            const SizedBox(height: 10),
            Text(
              isWeight
                  ? 'Each dot is a weight you entered.'
                  : 'Readings from: ${originLabel(readings.last.dataOrigin)}. '
                        'Gaps in the line are times when no reading was received — they are not shown as zero.',
              style: const TextStyle(fontSize: 14, color: HG.navyMuted, height: 1.4),
            ),
          ],
        ],
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({required this.metric, required this.points});

  final _Metric metric;
  final List<(DateTime, double?)> points;

  @override
  Widget build(BuildContext context) {
    final measured = [
      for (final p in points)
        if (p.$2 != null) p,
    ];
    final missing = points.length - measured.length;
    String f(double v) => '${v.toStringAsFixed(metric.digits)} ${metric.unit}';
    final latest = measured.isEmpty ? null : measured.last;
    final values = [for (final p in measured) p.$2!];
    return Card(
      key: const Key('trend-summary'),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Latest ${metric.label.toLowerCase()}', style: const TextStyle(fontSize: 14.5, color: HG.navyMuted)),
            const SizedBox(height: 2),
            Text(
              latest == null ? 'Unavailable' : f(latest.$2!),
              style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: HG.navy),
            ),
            if (latest != null)
              Text(fmtFriendly(latest.$1), style: const TextStyle(fontSize: 14.5, color: HG.navyMuted)),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                Pill('From ${fmtFriendly(points.first.$1)} to ${fmtFriendly(points.last.$1)}', icon: Icons.date_range),
                if (values.isNotEmpty)
                  Pill(
                    'Lowest ${f(values.reduce(math.min))} · highest ${f(values.reduce(math.max))}',
                    icon: Icons.swap_vert,
                  ),
                Pill('${measured.length} measured', icon: Icons.check),
                if (missing > 0)
                  Pill('$missing not received', icon: Icons.remove_circle_outline, fg: HG.amber, bg: HG.amberSoft),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// Line chart of real measurements; null values break the line rather than being interpolated.
class TrendChart extends StatelessWidget {
  const TrendChart({
    super.key,
    required this.title,
    required this.unit,
    required this.color,
    required this.points,
    this.digits = 0,
    this.showDots = false,
    this.dateAxis = false,
  });

  final String title;
  final String unit;
  final Color color;
  final List<(DateTime, double?)> points;
  final int digits;
  final bool showDots;
  final bool dateAxis;

  @override
  Widget build(BuildContext context) {
    final values = [
      for (final p in points)
        if (p.$2 != null) p.$2!,
    ];
    final latest = points.lastWhere((p) => p.$2 != null, orElse: () => (DateTime(0), null)).$2;
    final t0 = points.first.$1.millisecondsSinceEpoch.toDouble();
    final segments = <List<FlSpot>>[[]];
    for (final p in points) {
      if (p.$2 == null) {
        if (segments.last.isNotEmpty) segments.add([]);
      } else {
        segments.last.add(FlSpot((p.$1.millisecondsSinceEpoch - t0) / 1000, p.$2!));
      }
    }
    segments.removeWhere((s) => s.isEmpty);
    final lo = values.isEmpty ? 0.0 : values.reduce(math.min);
    final hi = values.isEmpty ? 1.0 : values.reduce(math.max);
    final pad = math.max((hi - lo) * 0.2, hi.abs() * 0.02 + 0.5);
    final spanS = (points.last.$1.millisecondsSinceEpoch - t0) / 1000;
    const labelStyle = TextStyle(fontSize: 12.5, color: HG.navyMuted);
    final fmt = dateAxis || spanS > 86400 ? DateFormat('d MMM') : DateFormat('HH:mm');

    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 14, 18, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    title,
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: HG.navy),
                  ),
                ),
                Text(
                  latest == null ? 'Latest unavailable' : 'Latest ${latest.toStringAsFixed(digits)} $unit',
                  style: TextStyle(fontSize: 12.5, color: color, fontWeight: FontWeight.w600),
                ),
              ],
            ),
            const SizedBox(height: 10),
            if (values.isEmpty)
              const SizedBox(
                height: 60,
                child: Center(
                  child: Text('Unavailable for this period', style: TextStyle(color: HG.navyMuted)),
                ),
              )
            else
              Semantics(
                label: '$title chart, ${values.length} measurements',
                child: SizedBox(
                  height: 230,
                  child: LineChart(
                    LineChartData(
                      minX: 0,
                      maxX: spanS <= 0 ? 1 : spanS,
                      minY: lo - pad,
                      maxY: hi + pad,
                      lineTouchData: LineTouchData(
                        touchTooltipData: LineTouchTooltipData(
                          getTooltipItems: (spots) => [
                            for (final s in spots)
                              LineTooltipItem(
                                '${s.y.toStringAsFixed(digits)} $unit\n'
                                '${DateFormat('d MMM, HH:mm').format(DateTime.fromMillisecondsSinceEpoch((t0 + s.x * 1000).round()))}',
                                const TextStyle(color: Colors.white, fontSize: 11.5),
                              ),
                          ],
                        ),
                      ),
                      lineBarsData: [
                        for (final seg in segments)
                          LineChartBarData(
                            spots: seg,
                            color: color,
                            barWidth: 2.5,
                            isCurved: false,
                            dotData: FlDotData(show: showDots || seg.length == 1),
                            belowBarData: BarAreaData(show: true, color: color.withValues(alpha: 0.07)),
                          ),
                      ],
                      titlesData: FlTitlesData(
                        topTitles: const AxisTitles(),
                        rightTitles: const AxisTitles(),
                        leftTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            reservedSize: 44,
                            getTitlesWidget: (v, meta) => (v == meta.min || v == meta.max)
                                ? const SizedBox.shrink()
                                : SideTitleWidget(
                                    meta: meta,
                                    child: Text(v.toStringAsFixed(digits), style: labelStyle),
                                  ),
                          ),
                        ),
                        bottomTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            reservedSize: 28,
                            interval: spanS <= 0 ? 1 : spanS / 3,
                            getTitlesWidget: (v, meta) => SideTitleWidget(
                              meta: meta,
                              child: Text(
                                fmt.format(DateTime.fromMillisecondsSinceEpoch((t0 + v * 1000).round())),
                                style: labelStyle,
                              ),
                            ),
                          ),
                        ),
                      ),
                      gridData: const FlGridData(drawVerticalLine: false),
                      borderData: FlBorderData(show: false),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
