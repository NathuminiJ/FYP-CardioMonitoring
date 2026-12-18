import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/backend_health.dart';
import '../state/backend_health_controller.dart';
import '../widgets/latency_chart.dart';

/// Phase 1 screen: live status of the CardioMonitoring backend. No patient or
/// physiological data is shown (monitoring features arrive in later phases).
class SystemStatusScreen extends StatelessWidget {
  const SystemStatusScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final controller = context.watch<BackendHealthController>();
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Heart Guard'),
        actions: [
          IconButton(
            tooltip: 'Refresh status',
            icon: const Icon(Icons.refresh),
            onPressed: controller.isLoading ? null : controller.refresh,
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: controller.refresh,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            const _PrototypeNotice(),
            const SizedBox(height: 16),
            Text('System status', style: textTheme.headlineSmall),
            const SizedBox(height: 4),
            Text(
              'Phase 1 foundation: this screen shows the live status of the '
              'CardioMonitoring backend. Monitoring features are added in later '
              'phases; no patient or physiological data is shown here.',
              style: textTheme.bodyMedium,
            ),
            const SizedBox(height: 16),
            _BackendStatusCard(controller: controller),
          ],
        ),
      ),
    );
  }
}

class _PrototypeNotice extends StatelessWidget {
  const _PrototypeNotice();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: const Color(0xFFFEF3C7),
        borderRadius: BorderRadius.circular(8),
      ),
      child: const Row(
        children: [
          Icon(Icons.science_outlined, size: 18, color: Color(0xFF92400E)),
          SizedBox(width: 8),
          Expanded(
            child: Text(
              'Research prototype · not for clinical use',
              style: TextStyle(
                color: Color(0xFF92400E),
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _BackendStatusCard extends StatelessWidget {
  const _BackendStatusCard({required this.controller});

  final BackendHealthController controller;

  @override
  Widget build(BuildContext context) {
    final health = controller.health;
    final error = controller.error;
    final Widget content;
    if (health != null) {
      content = _HealthDetails(health: health, endpoint: controller.endpoint);
    } else if (error != null && !controller.isLoading) {
      content = Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _StatusBadge(label: 'Unreachable', color: Color(0xFFB91C1C)),
          const SizedBox(height: 12),
          Text(error.message, key: const Key('health-error')),
          const SizedBox(height: 4),
          _DetailRow(label: 'Endpoint', value: controller.endpoint.toString()),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: controller.refresh,
            icon: const Icon(Icons.refresh),
            label: const Text('Retry'),
          ),
        ],
      );
    } else {
      content = const Row(
        children: [
          SizedBox.square(
            dimension: 20,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
          SizedBox(width: 12),
          Text('Contacting backend…'),
        ],
      );
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Backend API', style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 12),
            content,
          ],
        ),
      ),
    );
  }
}

class _HealthDetails extends StatelessWidget {
  const _HealthDetails({required this.health, required this.endpoint});

  final BackendHealth health;
  final Uri endpoint;

  static const _statusStyle = {
    ServiceStatus.healthy: ('Healthy', Color(0xFF047857)),
    ServiceStatus.degraded: ('Degraded', Color(0xFFB45309)),
    ServiceStatus.unhealthy: ('Unhealthy', Color(0xFFB91C1C)),
    ServiceStatus.unknown: ('Unknown', Color(0xFF475569)),
  };

  @override
  Widget build(BuildContext context) {
    final (label, color) = _statusStyle[health.status]!;
    final reportedAt = health.reportedAt;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _StatusBadge(label: label, color: color),
        const SizedBox(height: 12),
        _DetailRow(label: 'Endpoint', value: endpoint.toString()),
        _DetailRow(
          label: 'Service version',
          value: '${health.version ?? '—'} (API ${health.apiVersion ?? '—'})',
        ),
        _DetailRow(label: 'Environment', value: health.environment ?? '—'),
        _DetailRow(
          label: 'Reported at',
          value: reportedAt == null
              ? '—'
              : DateFormat('d MMM yyyy, HH:mm:ss').format(reportedAt.toLocal()),
        ),
        if (health.requestId != null)
          _DetailRow(label: 'Request ID', value: health.requestId!),
        const Divider(height: 32),
        Text(
          'Dependency checks',
          style: Theme.of(context).textTheme.titleSmall,
        ),
        for (final check in health.checks)
          ListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            leading: Icon(
              check.isUp ? Icons.check_circle : Icons.error,
              color: check.isUp
                  ? const Color(0xFF047857)
                  : const Color(0xFFB91C1C),
            ),
            title: Text(check.name),
            subtitle: Text(
              '${check.status} · ${check.critical ? 'critical' : 'non-critical'}'
              '${check.check == null ? '' : ' · ${check.check}'}',
            ),
            trailing: Text(
              check.latencyMs == null
                  ? '—'
                  : '${check.latencyMs!.toStringAsFixed(3)} ms',
            ),
          ),
        const SizedBox(height: 8),
        LatencyChart(checks: health.checks),
      ],
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge({required this.label, required this.color});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        label,
        key: const Key('overall-status'),
        style: TextStyle(color: color, fontWeight: FontWeight.w600),
      ),
    );
  }
}

class _DetailRow extends StatelessWidget {
  const _DetailRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 120,
            child: Text(
              label,
              style: textTheme.bodyMedium?.copyWith(
                color: const Color(0xFF64748B),
              ),
            ),
          ),
          Expanded(child: SelectableText(value, style: textTheme.bodyMedium)),
        ],
      ),
    );
  }
}
