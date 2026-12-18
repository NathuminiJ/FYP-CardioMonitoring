import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:material_ui/material_ui.dart';

import '../models/backend_health.dart';
import 'axis_scale.dart';

/// Bar chart of the dependency-check latencies measured by the backend.
class LatencyChart extends StatelessWidget {
  const LatencyChart({super.key, required this.checks});

  final List<DependencyCheck> checks;

  @override
  Widget build(BuildContext context) {
    final measured = [
      for (final check in checks)
        if (check.latencyMs != null) check,
    ];
    if (measured.isEmpty) {
      return const SizedBox.shrink();
    }
    final theme = Theme.of(context);
    final labelStyle = theme.textTheme.bodySmall;
    final scale = AxisScale.forMaximum(
      measured.map((c) => c.latencyMs!).reduce(math.max),
    );

    return Semantics(
      label: 'Dependency check latency in milliseconds',
      child: SizedBox(
        height: 180,
        child: BarChart(
          BarChartData(
            maxY: scale.max,
            alignment: BarChartAlignment.spaceAround,
            barGroups: [
              for (var i = 0; i < measured.length; i++)
                BarChartGroupData(
                  x: i,
                  barRods: [
                    BarChartRodData(
                      toY: measured[i].latencyMs!,
                      color: theme.colorScheme.primary,
                      width: 28,
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ],
                ),
            ],
            titlesData: FlTitlesData(
              topTitles: const AxisTitles(),
              rightTitles: const AxisTitles(),
              leftTitles: AxisTitles(
                axisNameWidget: Text('ms', style: labelStyle),
                sideTitles: SideTitles(
                  showTitles: true,
                  reservedSize: 44,
                  interval: scale.interval,
                  getTitlesWidget: (value, meta) => SideTitleWidget(
                    meta: meta,
                    child: Text(scale.format(value), style: labelStyle),
                  ),
                ),
              ),
              bottomTitles: AxisTitles(
                sideTitles: SideTitles(
                  showTitles: true,
                  reservedSize: 28,
                  getTitlesWidget: (value, meta) {
                    final index = value.toInt();
                    if (index < 0 || index >= measured.length) {
                      return const SizedBox.shrink();
                    }
                    return SideTitleWidget(
                      meta: meta,
                      child: Text(measured[index].name, style: labelStyle),
                    );
                  },
                ),
              ),
            ),
            borderData: FlBorderData(show: false),
            gridData: FlGridData(
              drawVerticalLine: false,
              horizontalInterval: scale.interval,
            ),
          ),
        ),
      ),
    );
  }
}
