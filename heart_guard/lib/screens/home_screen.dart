import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/patient_data.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';
import 'report_screen.dart' show openSymptomPage, openWeightPage;

/// Readings older than this are flagged as not current.
const staleAfter = Duration(minutes: 2);

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    final session = context.watch<SessionController>();
    final snap = data.monitoring;
    return RefreshIndicator(
      onRefresh: data.refreshAll,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 28),
        children: [
          Semantics(
            header: true,
            child: Text(
              'Hello, ${session.user?.firstName ?? 'there'}',
              style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w800, color: HG.navy),
            ),
          ),
          const SizedBox(height: 2),
          Text(
            DateFormat('EEEE d MMMM').format(DateTime.now()),
            style: const TextStyle(fontSize: 15, color: HG.navyMuted),
          ),
          const SizedBox(height: 16),
          if (data.monitoringError != null)
            ErrorPanel(
              'Live monitoring is unavailable: ${data.monitoringError} '
              'Your readings will appear again once the connection returns.',
              onRetry: data.loadMonitoring,
            )
          else if (snap == null)
            const Padding(
              padding: EdgeInsets.all(32),
              child: Center(child: CircularProgressIndicator(semanticsLabel: 'Loading your readings')),
            )
          else ...[
            WearableStatusCard(snapshot: snap),
            if (snap.activeAlerts.isNotEmpty) ...[
              const SizedBox(height: 12),
              _CareTeamBanner(count: snap.activeAlerts.length),
            ],
          ],
          const SizedBox(height: 16),
          const _Shortcuts(),
          if (snap != null && data.monitoringError == null) ...[
            const SectionTitle('Your latest readings'),
            _LatestReadings(reading: snap.latestReading),
            const SectionTitle('Heart recording check'),
            _EcgCheckCard(result: snap.latestModelResult, explanation: data.explanation),
          ],
          SectionTitle('Recent updates', trailing: data.unreadCount > 0 ? Pill('${data.unreadCount} new') : null),
          _RecentNotifications(data: data),
          const SizedBox(height: 18),
          const ResearchNotice(compact: true),
        ],
      ),
    );
  }
}

typedef ConnectionView = ({String label, String detail, Color fg, Color bg, IconData icon});

ConnectionView connectionState(MonitoringSnapshot snap) {
  final seen = snap.device?.lastSeenAt ?? snap.latestReading?.measuredAt;
  if (snap.device == null) {
    return (
      label: 'No wearable assigned',
      detail: 'Your care team will set up your wearable.',
      fg: HG.navyMuted,
      bg: HG.slateSoft,
      icon: Icons.watch_off_outlined,
    );
  }
  if (seen == null) {
    return (
      label: 'Waiting for first data',
      detail: 'Put on your wearable and switch it on.',
      fg: HG.navyMuted,
      bg: HG.slateSoft,
      icon: Icons.hourglass_empty,
    );
  }
  // The backend marks a device 'inactive' when it reports a disconnection, even if it was heard from recently.
  if (snap.device!.status == 'inactive' || DateTime.now().difference(seen) > staleAfter) {
    return (
      label: 'Wearable not connected',
      detail: 'Last heard from ${fmtRelative(seen)}. Check it is switched on, charged and nearby.',
      fg: HG.amber,
      bg: HG.amberSoft,
      icon: Icons.portable_wifi_off,
    );
  }
  return (
    label: 'Wearable connected',
    detail: 'Last heard from ${fmtRelative(seen)}.',
    fg: HG.green,
    bg: HG.greenSoft,
    icon: Icons.sensors,
  );
}

String signalLabel(String? quality) => switch (quality) {
  null => 'Unknown',
  'good' => 'Good',
  'fair' || 'acceptable' => 'Fair',
  'warming_up' => 'Starting up',
  _ => 'Weak',
};

class WearableStatusCard extends StatelessWidget {
  const WearableStatusCard({super.key, required this.snapshot});

  final MonitoringSnapshot snapshot;

  @override
  Widget build(BuildContext context) {
    final conn = connectionState(snapshot);
    final reading = snapshot.latestReading;
    final battery = snapshot.device?.battery ?? reading?.battery;
    final quality = reading?.signalQuality;
    final lowBattery = battery != null && battery < 20;
    final weakSignal = quality != null && quality != 'good';
    return Semantics(
      container: true,
      label: 'Wearable status',
      child: Card(
        key: const Key('monitoring-status'),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(color: conn.bg, borderRadius: BorderRadius.circular(14)),
                    child: Icon(conn.icon, color: conn.fg, size: 28),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          conn.label,
                          style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: conn.fg),
                        ),
                        const SizedBox(height: 2),
                        Text(conn.detail, style: const TextStyle(fontSize: 14.5, color: HG.navyMuted, height: 1.35)),
                      ],
                    ),
                  ),
                ],
              ),
              if (snapshot.device != null) ...[
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: _StatusFact(
                        icon: lowBattery ? Icons.battery_alert : Icons.battery_std,
                        label: 'Battery',
                        value: fmtNum(battery, unit: '%'),
                        warn: lowBattery,
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: _StatusFact(
                        icon: Icons.graphic_eq,
                        label: 'Signal',
                        value: signalLabel(quality),
                        warn: weakSignal,
                      ),
                    ),
                  ],
                ),
              ],
              if (lowBattery || weakSignal) ...[
                const SizedBox(height: 12),
                _Hint(
                  icon: Icons.tips_and_updates_outlined,
                  text: [
                    if (lowBattery) 'Please charge your wearable soon.',
                    if (weakSignal)
                      'Readings may be less reliable. Check the wearable fits snugly and touches your skin.',
                  ].join(' '),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _StatusFact extends StatelessWidget {
  const _StatusFact({required this.icon, required this.label, required this.value, this.warn = false});

  final IconData icon;
  final String label;
  final String value;
  final bool warn;

  @override
  Widget build(BuildContext context) {
    final fg = warn ? HG.amber : HG.navy;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(color: warn ? HG.amberSoft : HG.slateSoft, borderRadius: BorderRadius.circular(12)),
      child: Row(
        children: [
          Icon(icon, color: fg, size: 22),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: const TextStyle(fontSize: 13, color: HG.navyMuted)),
                Text(
                  value,
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: fg),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Hint extends StatelessWidget {
  const _Hint({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 20, color: HG.amber),
        const SizedBox(width: 8),
        Expanded(
          child: Text(text, style: const TextStyle(fontSize: 14.5, color: Color(0xFF78350F), height: 1.4)),
        ),
      ],
    );
  }
}

class _CareTeamBanner extends StatelessWidget {
  const _CareTeamBanner({required this.count});

  final int count;

  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('care-team-banner'),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: HG.tealSoft,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFB7E1DB)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.assignment_ind_outlined, color: HG.teal, size: 24),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              'Your care team has been asked to look at $count monitoring '
              '${count == 1 ? 'update' : 'updates'}. If you feel unwell, contact them or emergency services — '
              "don't wait for a reply in this app.",
              style: const TextStyle(fontSize: 15, color: HG.navy, height: 1.4),
            ),
          ),
        ],
      ),
    );
  }
}

class _Shortcuts extends StatelessWidget {
  const _Shortcuts();

  @override
  Widget build(BuildContext context) {
    final scale = MediaQuery.textScalerOf(context).scale(1);
    final buttons = [
      _ShortcutButton(
        key: const Key('home-report-symptom'),
        icon: Icons.healing_outlined,
        label: 'Report a symptom',
        onTap: () => openSymptomPage(context),
      ),
      _ShortcutButton(
        key: const Key('home-record-weight'),
        icon: Icons.monitor_weight_outlined,
        label: 'Record my weight',
        onTap: () => openWeightPage(context),
      ),
    ];
    if (scale > 1.5) {
      return Column(children: [buttons[0], const SizedBox(height: 10), buttons[1]]);
    }
    return Row(
      children: [
        Expanded(child: buttons[0]),
        const SizedBox(width: 10),
        Expanded(child: buttons[1]),
      ],
    );
  }
}

class _ShortcutButton extends StatelessWidget {
  const _ShortcutButton({super.key, required this.icon, required this.label, required this.onTap});

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: HG.teal,
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 72),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
              child: Row(
                children: [
                  Icon(icon, color: Colors.white, size: 28),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      label,
                      style: const TextStyle(color: Colors.white, fontSize: 16.5, fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _LatestReadings extends StatelessWidget {
  const _LatestReadings({required this.reading});

  final Reading? reading;

  @override
  Widget build(BuildContext context) {
    final r = reading;
    if (r == null) {
      return const EmptyPanel('No readings have been received from your wearable yet.', icon: Icons.sensors_off);
    }
    final stale = r.measuredAt == null || DateTime.now().difference(r.measuredAt!) > staleAfter;
    final tiles = [
      _Vital(
        'Heart rate',
        fmtNum(r.heartRate),
        'bpm',
        Icons.favorite_outline,
        const Color(0xFFBE123C),
        available: r.heartRate != null,
        reason: r.missingReasons['heart_rate'],
      ),
      _Vital(
        'Blood oxygen',
        fmtNum(r.spo2, digits: 1),
        '%',
        Icons.water_drop_outlined,
        const Color(0xFF0369A1),
        available: r.spo2 != null,
        reason: r.missingReasons['spo2'],
      ),
      _Vital(
        'Temperature',
        fmtNum(r.temperature, digits: 1),
        '°C',
        Icons.thermostat_outlined,
        const Color(0xFFC2410C),
        available: r.temperature != null,
        reason: r.missingReasons['skin_temperature'],
      ),
      _Vital(
        'Activity',
        r.activity == null ? 'Unavailable' : titleCase(r.activity),
        '',
        Icons.directions_walk_outlined,
        HG.teal,
        available: r.activity != null,
        reason: r.missingReasons['activity'] ?? r.missingReasons['movement_index'],
      ),
    ];
    final scale = MediaQuery.textScalerOf(context).scale(1);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          key: Key(stale ? 'readings-stale' : 'readings-current'),
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          margin: const EdgeInsets.only(bottom: 10),
          decoration: BoxDecoration(
            color: stale ? HG.amberSoft : HG.slateSoft,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(stale ? Icons.history_toggle_off : Icons.schedule, size: 20, color: stale ? HG.amber : HG.navyMuted),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  stale
                      ? 'These readings are from ${fmtFriendly(r.measuredAt)} and may not be current.'
                      : 'Measured ${fmtFriendly(r.measuredAt)} (${fmtRelative(r.measuredAt)}).',
                  style: TextStyle(fontSize: 14.5, color: stale ? const Color(0xFF78350F) : HG.navyMuted),
                ),
              ),
            ],
          ),
        ),
        LayoutBuilder(
          builder: (context, c) {
            // Four columns only when each card has room for a full label such as "Temperature" (~180 px each).
            final cols = scale > 1.5 ? 1 : (c.maxWidth >= 760 * scale ? 4 : 2);
            final w = (c.maxWidth - (cols - 1) * 10) / cols;
            return Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [for (final t in tiles) SizedBox(width: w, child: t)],
            );
          },
        ),
        const SizedBox(height: 8),
        Text(
          'Readings from: ${originLabel(r.dataOrigin)}',
          key: const Key('reading-origin'),
          style: const TextStyle(fontSize: 13.5, color: HG.navyMuted),
        ),
      ],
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
    return Semantics(
      container: true,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(icon, size: 22, color: color),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      label,
                      style: const TextStyle(fontSize: 15, color: HG.navyMuted, fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              if (available)
                Text.rich(
                  TextSpan(
                    children: [
                      TextSpan(
                        text: value,
                        style: const TextStyle(fontSize: 32, fontWeight: FontWeight.w800, color: HG.navy),
                      ),
                      if (unit.isNotEmpty)
                        TextSpan(
                          text: ' $unit',
                          style: const TextStyle(fontSize: 16, color: HG.navyMuted),
                        ),
                    ],
                  ),
                )
              else ...[
                const Text(
                  'Unavailable',
                  style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: HG.navyMuted),
                ),
                Text(missingReasonLabel(reason), style: const TextStyle(fontSize: 13.5, color: HG.navyMuted)),
              ],
            ],
          ),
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
      return const EmptyPanel('No heart recording has been checked yet.', icon: Icons.monitor_heart_outlined);
    }
    final flagged = r.aboveThreshold!;
    final factors = explanation?.factors ?? const [];
    return Card(
      key: const Key('ecg-check'),
      clipBehavior: Clip.antiAlias,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      flagged ? Icons.forward_to_inbox_outlined : Icons.inbox_outlined,
                      color: flagged ? HG.teal : HG.navyMuted,
                      size: 26,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        flagged
                            ? 'Your recent heart recording was shared with your care team'
                            : 'Your recent heart recording was not flagged',
                        style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: HG.navy),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  flagged
                      ? 'A research computer check asked a clinician to look at it. '
                            'This is not a diagnosis and does not mean you are having a heart attack.'
                      : 'A research computer check did not ask a clinician to look at it. '
                            'This check cannot tell you how your heart is doing — keep following your care plan.',
                  style: const TextStyle(fontSize: 15, height: 1.45, color: HG.navy),
                ),
                if (r.createdAt != null) ...[
                  const SizedBox(height: 6),
                  Text(
                    'Checked ${fmtFriendly(r.createdAt)}',
                    style: const TextStyle(fontSize: 13.5, color: HG.navyMuted),
                  ),
                ],
              ],
            ),
          ),
          const Divider(height: 1),
          ExpansionTile(
            key: const Key('ecg-more'),
            title: const Text('About this check', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
            childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'The check looks at the shape and timing of the waves in your heart recording. It is part of a '
                'university research project, has not been tested for medical use and does not predict future '
                'heart problems.',
                style: TextStyle(fontSize: 14.5, height: 1.45),
              ),
              if (factors.isNotEmpty) ...[
                const SizedBox(height: 10),
                Text(
                  'Technical measurements the research model weighed most (shared with your care team):',
                  style: const TextStyle(fontSize: 13.5, color: HG.navyMuted, fontWeight: FontWeight.w600),
                ),
                const SizedBox(height: 6),
                for (final f in factors.take(3))
                  Padding(
                    padding: const EdgeInsets.only(bottom: 4),
                    child: Text('• ${f.description}', style: const TextStyle(fontSize: 13.5, color: HG.navyMuted)),
                  ),
              ],
            ],
          ),
        ],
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
              minVerticalPadding: 10,
              leading: Icon(
                n.isRead ? Icons.mark_email_read_outlined : Icons.mark_email_unread_outlined,
                color: n.isRead ? HG.navyMuted : HG.teal,
              ),
              title: Text(
                patientHeadline(n.message),
                maxLines: 3,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontWeight: n.isRead ? FontWeight.w400 : FontWeight.w600, fontSize: 15),
              ),
              subtitle: Text(fmtFriendly(n.createdAt), style: const TextStyle(fontSize: 13.5)),
            ),
        ],
      ),
    );
  }
}
