import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/patient_data.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';

/// Readings older than this are flagged as not current.
const staleAfter = Duration(minutes: 2);

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    final session = context.watch<SessionController>();
    final snap = data.monitoring;
    final reading = snap?.latestReading;
    return RefreshIndicator(
      onRefresh: data.refreshAll,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          Text('Hello, ${session.user?.firstName ?? 'there'}',
              style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: HG.navy)),
          const SizedBox(height: 2),
          Text(
            'Monitoring profile ${session.profile?.displayCode ?? ''}',
            style: const TextStyle(color: HG.navyMuted),
          ),
          const SizedBox(height: 14),
          if (data.monitoringError != null)
            ErrorPanel(
              'Live monitoring is unavailable: ${data.monitoringError}',
              onRetry: data.loadMonitoring,
            )
          else if (snap == null)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: CircularProgressIndicator()),
            )
          else ...[
            _StatusCard(snapshot: snap),
            const SectionTitle('Latest readings'),
            _VitalsGrid(reading: reading),
            if (reading != null) ...[
              const SizedBox(height: 8),
              Text(
                'Source: ${originLabel(reading.dataOrigin)} · measured ${fmtDateTime(reading.measuredAt)}',
                style: const TextStyle(fontSize: 12, color: HG.navyMuted),
              ),
            ],
            const SectionTitle('Research ECG check'),
            _EcgCheckCard(result: snap.latestModelResult, explanation: data.explanation),
          ],
          SectionTitle('Recent updates', trailing: data.unreadCount > 0 ? Pill('${data.unreadCount} unread') : null),
          _RecentNotifications(data: data),
          const SizedBox(height: 18),
          const ResearchNotice(compact: true),
        ],
      ),
    );
  }
}

({String label, Color fg, Color bg, IconData icon}) connectionState(MonitoringSnapshot snap) {
  final seen = snap.device?.lastSeenAt ?? snap.latestReading?.measuredAt;
  if (snap.device == null) {
    return (label: 'No wearable assigned', fg: HG.navyMuted, bg: HG.slateSoft, icon: Icons.watch_off_outlined);
  }
  if (seen == null) {
    return (label: 'Waiting for first data', fg: HG.navyMuted, bg: HG.slateSoft, icon: Icons.hourglass_empty);
  }
  if (DateTime.now().difference(seen) > staleAfter) {
    return (label: 'Wearable not connected', fg: HG.amber, bg: HG.amberSoft, icon: Icons.portable_wifi_off);
  }
  return (label: 'Wearable connected', fg: HG.green, bg: HG.greenSoft, icon: Icons.sensors);
}

class _StatusCard extends StatelessWidget {
  const _StatusCard({required this.snapshot});

  final MonitoringSnapshot snapshot;

  @override
  Widget build(BuildContext context) {
    final conn = connectionState(snapshot);
    final reading = snapshot.latestReading;
    final battery = snapshot.device?.battery ?? reading?.battery;
    final quality = reading?.signalQuality;
    final seen = snapshot.device?.lastSeenAt ?? reading?.measuredAt;
    final review = snapshot.activeAlerts.isNotEmpty;
    return Card(
      key: const Key('monitoring-status'),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: conn.bg, borderRadius: BorderRadius.circular(12)),
                  child: Icon(conn.icon, color: conn.fg),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(conn.label,
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: conn.fg)),
                      Text('Last update ${fmtRelative(seen)}',
                          style: const TextStyle(fontSize: 13, color: HG.navyMuted)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                Pill('Battery ${fmtNum(battery, unit: '%')}',
                    icon: Icons.battery_std,
                    fg: battery != null && battery < 20 ? HG.amber : HG.navyMuted,
                    bg: battery != null && battery < 20 ? HG.amberSoft : HG.slateSoft),
                Pill('${conn.fg == HG.green ? 'Signal' : 'Last signal'} ${titleCase(quality)}',
                    icon: Icons.graphic_eq,
                    fg: quality == 'good' ? HG.green : (quality == null ? HG.navyMuted : HG.amber),
                    bg: quality == 'good' ? HG.greenSoft : (quality == null ? HG.slateSoft : HG.amberSoft)),
                if (snapshot.device != null) Pill(snapshot.device!.deviceId, icon: Icons.watch_outlined),
              ],
            ),
            if (quality != null && quality != 'good') ...[
              const SizedBox(height: 10),
              const Text(
                'Signal quality is reduced. Check the wearable is fitted snugly and the sensors touch the skin.',
                style: TextStyle(fontSize: 13, color: HG.amber),
              ),
            ],
            if (review) ...[
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: HG.tealSoft, borderRadius: BorderRadius.circular(10)),
                child: Row(
                  children: [
                    const Icon(Icons.assignment_ind_outlined, size: 18, color: HG.teal),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Your care team has ${snapshot.activeAlerts.length} monitoring '
                        '${snapshot.activeAlerts.length == 1 ? 'item' : 'items'} to review. '
                        'Contact them if you feel unwell.',
                        style: const TextStyle(fontSize: 13, color: HG.navy),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _VitalsGrid extends StatelessWidget {
  const _VitalsGrid({required this.reading});

  final Reading? reading;

  @override
  Widget build(BuildContext context) {
    final r = reading;
    final tiles = [
      _Vital('Heart rate', fmtNum(r?.heartRate), 'bpm', Icons.favorite_outline, const Color(0xFFBE123C),
          available: r?.heartRate != null, reason: r?.missingReasons['heart_rate']),
      _Vital('Blood oxygen', fmtNum(r?.spo2, digits: 1), '% SpO₂', Icons.water_drop_outlined, const Color(0xFF0369A1),
          available: r?.spo2 != null, reason: r?.missingReasons['spo2']),
      _Vital('Temperature', fmtNum(r?.temperature, digits: 1), '°C', Icons.thermostat_outlined,
          const Color(0xFFC2410C),
          available: r?.temperature != null, reason: r?.missingReasons['skin_temperature']),
      _Vital('Activity', r?.activity == null ? 'Unavailable' : titleCase(r!.activity), '',
          Icons.directions_walk_outlined, HG.teal,
          available: r?.activity != null, reason: r?.missingReasons['movement_index']),
    ];
    return LayoutBuilder(
      builder: (context, c) {
        final cols = c.maxWidth > 520 ? 4 : 2;
        final w = (c.maxWidth - (cols - 1) * 10) / cols;
        return Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [for (final t in tiles) SizedBox(width: w, child: t)],
        );
      },
    );
  }
}

class _Vital extends StatelessWidget {
  const _Vital(this.label, this.value, this.unit, this.icon, this.color, {required this.available, this.reason});

  final String label;
  final String value;
  final String unit;
  final IconData icon;
  final Color color;
  final bool available;
  final String? reason;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Icon(icon, size: 18, color: color),
              const SizedBox(width: 6),
              Expanded(
                child: Text(label,
                    style: const TextStyle(fontSize: 12.5, color: HG.navyMuted, fontWeight: FontWeight.w600)),
              ),
            ]),
            const SizedBox(height: 10),
            if (available)
              Text.rich(TextSpan(children: [
                TextSpan(
                    text: value,
                    style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: HG.navy)),
                if (unit.isNotEmpty)
                  TextSpan(text: ' $unit', style: const TextStyle(fontSize: 13, color: HG.navyMuted)),
              ]))
            else ...[
              const Text('Unavailable',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: HG.navyMuted)),
              if (reason != null)
                Text(titleCase(reason), style: const TextStyle(fontSize: 11.5, color: HG.navyMuted)),
            ],
          ],
        ),
      ),
    );
  }
}

class _EcgCheckCard extends StatelessWidget {
  const _EcgCheckCard({required this.result, required this.explanation});

  final ModelResult? result;
  final PatientExplanation? explanation;

  @override
  Widget build(BuildContext context) {
    final r = result;
    if (r == null || r.status != 'completed' || r.aboveThreshold == null) {
      return const EmptyPanel('No research ECG check is available yet.', icon: Icons.monitor_heart_outlined);
    }
    final flagged = r.aboveThreshold!;
    return Card(
      key: const Key('ecg-check'),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              Icon(flagged ? Icons.flag_outlined : Icons.check_circle_outline, color: flagged ? HG.amber : HG.teal),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  flagged ? 'ECG pattern shared with your care team for review' : 'No ECG pattern flagged for review',
                  style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: HG.navy),
                ),
              ),
            ]),
            const SizedBox(height: 8),
            Text(
              flagged
                  ? 'An experimental research model flagged your most recent ECG recording so a clinician can look at it. '
                      'This is not a diagnosis and does not mean you are having a heart attack.'
                  : 'The experimental research model did not flag your most recent ECG recording. '
                      'This does not confirm that your heart is healthy—keep following your care plan.',
              style: const TextStyle(fontSize: 13.5, height: 1.4, color: HG.navy),
            ),
            if (explanation != null && explanation!.factors.isNotEmpty) ...[
              const SizedBox(height: 12),
              const Text('What the model looked at',
                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: HG.navyMuted)),
              const SizedBox(height: 6),
              for (final f in explanation!.factors.take(3))
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Icon(f.raisesScore ? Icons.arrow_upward : Icons.arrow_downward,
                        size: 15, color: f.raisesScore ? HG.amber : HG.teal),
                    const SizedBox(width: 6),
                    Expanded(child: Text(f.description, style: const TextStyle(fontSize: 13))),
                  ]),
                ),
              if (explanation!.limitations != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(explanation!.limitations!,
                      style: const TextStyle(fontSize: 11.5, color: HG.navyMuted, fontStyle: FontStyle.italic)),
                ),
            ],
          ],
        ),
      ),
    );
  }
}

class _RecentNotifications extends StatelessWidget {
  const _RecentNotifications({required this.data});

  final PatientDataController data;

  @override
  Widget build(BuildContext context) {
    final items = data.notifications;
    if (items == null) {
      return data.notificationsError != null
          ? ErrorPanel(data.notificationsError!, onRetry: data.loadNotifications)
          : const SizedBox(height: 40, child: Center(child: CircularProgressIndicator()));
    }
    if (items.isEmpty) return const EmptyPanel('No updates yet.', icon: Icons.notifications_none);
    return Card(
      child: Column(
        children: [
          for (final n in items.take(3))
            ListTile(
              dense: true,
              leading: Icon(n.isRead ? Icons.mark_email_read_outlined : Icons.mark_email_unread_outlined,
                  color: n.isRead ? HG.navyMuted : HG.teal),
              title: Text(n.message.split('This is an experimental').first.trim(),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontWeight: n.isRead ? FontWeight.w400 : FontWeight.w600, fontSize: 13.5)),
              subtitle: Text(fmtRelative(n.createdAt), style: const TextStyle(fontSize: 12)),
            ),
        ],
      ),
    );
  }
}
