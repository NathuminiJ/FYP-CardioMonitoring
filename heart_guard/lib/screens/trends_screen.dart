import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/patient_controllers.dart';
import '../ui/theme.dart';

class TrendsScreen extends StatelessWidget {
  const TrendsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    final readings = [...?data.telemetry]
      ..removeWhere((r) => r.measuredAt == null)
      ..sort((a, b) => a.measuredAt!.compareTo(b.measuredAt!));
    final weights = [...?data.weights]
      ..removeWhere((w) => w.measuredAt == null)
      ..sort((a, b) => a.measuredAt!.compareTo(b.measuredAt!));
    return RefreshIndicator(
      onRefresh: () => Future.wait([data.loadTelemetry(), data.loadWeights()]),
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
        children: [
          SectionTitle('Physiological readings',
              trailing: readings.isEmpty ? null : Pill('${readings.length} readings')),
          if (data.telemetryError != null)
            ErrorPanel(data.telemetryError!, onRetry: data.loadTelemetry)
          else if (data.telemetry == null)
            const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
          else if (readings.isEmpty)
            const EmptyPanel('No readings have been received from your wearable yet.', icon: Icons.sensors_off)
          else ...[
            Text(
              '${fmtDateTime(readings.first.measuredAt)} – ${fmtDateTime(readings.last.measuredAt)}. '
              'Gaps mean the reading was unavailable.',
              style: const TextStyle(fontSize: 12, color: HG.navyMuted),
            ),
            const SizedBox(height: 10),
            TrendChart(
              title: 'Heart rate',
              unit: 'bpm',
              color: const Color(0xFFBE123C),
              points: [for (final r in readings) (r.measuredAt!, r.heartRate)],
            ),
            const SizedBox(height: 10),
            TrendChart(
              title: 'Blood oxygen (SpO₂)',
              unit: '%',
              color: const Color(0xFF0369A1),
              digits: 1,
              points: [for (final r in readings) (r.measuredAt!, r.spo2)],
            ),
            const SizedBox(height: 10),
            TrendChart(
              title: 'Skin temperature',
              unit: '°C',
              color: const Color(0xFFC2410C),
              digits: 1,
              points: [for (final r in readings) (r.measuredAt!, r.temperature)],
            ),
          ],
          SectionTitle('Weight', trailing: weights.isEmpty ? null : Pill('${weights.length} entries')),
          if (data.weightsError != null)
            ErrorPanel(data.weightsError!, onRetry: data.loadWeights)
          else if (data.weights == null)
            const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()))
          else if (weights.isEmpty)
            const EmptyPanel('No weight entries yet. Add one from the Report tab.', icon: Icons.monitor_weight_outlined)
          else
            TrendChart(
              title: 'Body weight',
              unit: 'kg',
              color: HG.teal,
              digits: 1,
              showDots: true,
              dateAxis: true,
              points: [for (final w in weights) (w.measuredAt!, w.weightKg)],
            ),
        ],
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
    final values = [for (final p in points) if (p.$2 != null) p.$2!];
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
    final labelStyle = const TextStyle(fontSize: 10.5, color: HG.navyMuted);
    final fmt = dateAxis || spanS > 86400 ? DateFormat('d MMM') : DateFormat('HH:mm');

    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 14, 18, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Expanded(
                  child: Text(title, style: const TextStyle(fontWeight: FontWeight.w700, color: HG.navy))),
              Text(latest == null ? 'Latest unavailable' : 'Latest ${latest.toStringAsFixed(digits)} $unit',
                  style: TextStyle(fontSize: 12.5, color: color, fontWeight: FontWeight.w600)),
            ]),
            const SizedBox(height: 10),
            if (values.isEmpty)
              const SizedBox(
                  height: 60, child: Center(child: Text('Unavailable for this period', style: TextStyle(color: HG.navyMuted))))
            else
              Semantics(
                label: '$title chart, ${values.length} measurements',
                child: SizedBox(
                  height: 150,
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
                                '${DateFormat('d MMM HH:mm:ss').format(DateTime.fromMillisecondsSinceEpoch((t0 + s.x * 1000).round()))}',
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
                            barWidth: 2,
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
                            reservedSize: 38,
                            getTitlesWidget: (v, meta) => (v == meta.min || v == meta.max)
                                ? const SizedBox.shrink()
                                : SideTitleWidget(meta: meta, child: Text(v.toStringAsFixed(digits), style: labelStyle)),
                          ),
                        ),
                        bottomTitles: AxisTitles(
                          sideTitles: SideTitles(
                            showTitles: true,
                            reservedSize: 22,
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

