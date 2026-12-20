import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/backend_health_controller.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';
import 'home_screen.dart' show WearableStatusCard, connectionState, signalLabel;
import 'system_status_screen.dart';

const _sensorLabels = {
  'heart_rate': 'Heart rate',
  'spo2': 'Blood oxygen',
  'skin_temperature': 'Skin temperature',
  'movement_index': 'Movement',
  'activity': 'Movement',
  'ecg': 'Heart recording (ECG)',
};

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final session = context.watch<SessionController>();
    final data = context.watch<PatientDataController>();
    final user = session.user;
    final profile = session.profile;
    final snap = data.monitoring;
    final reading = snap?.latestReading;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
      children: [
        const SectionTitle('About me'),
        Card(
          child: Column(
            children: [
              ListTile(
                minVerticalPadding: 12,
                leading: CircleAvatar(
                  radius: 24,
                  backgroundColor: HG.tealSoft,
                  child: Text(
                    (user?.name.isNotEmpty ?? false) ? user!.name.characters.first.toUpperCase() : '?',
                    style: const TextStyle(color: HG.teal, fontWeight: FontWeight.w700, fontSize: 20),
                  ),
                ),
                title: Text(user?.name ?? '', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17)),
                subtitle: Text(user?.email ?? '', style: const TextStyle(fontSize: 14.5)),
              ),
              const Divider(height: 1),
              _Row('Monitoring number', profile?.displayCode ?? '—'),
              _Row('Monitoring', titleCase(profile?.monitoringStatus)),
              _Row('Left hospital', profile?.dischargeDate ?? 'Not recorded'),
            ],
          ),
        ),
        const SectionTitle('My wearable'),
        if (data.monitoringError != null)
          ErrorPanel('Wearable status is unavailable: ${data.monitoringError}', onRetry: data.loadMonitoring)
        else if (snap == null)
          const Center(child: CircularProgressIndicator())
        else if (snap.device == null)
          const EmptyPanel(
            'No wearable is assigned to you yet. Your care team will set one up.',
            icon: Icons.watch_off_outlined,
          )
        else ...[
          WearableStatusCard(snapshot: snap),
          const SizedBox(height: 10),
          Card(
            key: const Key('wearable-card'),
            clipBehavior: Clip.antiAlias,
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 14, 16, 4),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: Text('What your wearable is measuring', style: Theme.of(context).textTheme.titleMedium),
                  ),
                ),
                if (reading == null || reading.sensors.isEmpty)
                  const Padding(
                    padding: EdgeInsets.fromLTRB(16, 4, 16, 14),
                    child: Text(
                      'Not known yet — no readings received.',
                      style: TextStyle(color: HG.navyMuted, fontSize: 15),
                    ),
                  )
                else
                  for (final e in reading.sensors.entries)
                    ListTile(
                      leading: Icon(
                        e.value ? Icons.check_circle : Icons.error_outline,
                        color: e.value ? HG.green : HG.amber,
                        size: 24,
                      ),
                      title: Text(_sensorLabels[e.key] ?? titleCase(e.key), style: const TextStyle(fontSize: 15.5)),
                      subtitle: Text(
                        e.value ? 'Working' : missingReasonLabel(reading.missingReasons[e.key]),
                        style: TextStyle(
                          color: e.value ? HG.green : HG.amber,
                          fontSize: 14.5,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                const Divider(height: 1),
                ExpansionTile(
                  key: const Key('wearable-technical'),
                  title: const Text('Technical details', style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w600)),
                  children: [
                    _Row('Wearable ID', snap.device!.deviceId),
                    _Row('Connection', connectionState(snap).label),
                    _Row('Last contact', fmtFriendly(snap.device!.lastSeenAt)),
                    _Row('Battery', fmtNum(snap.device!.battery ?? reading?.battery, unit: '%')),
                    _Row('Signal', signalLabel(reading?.signalQuality)),
                    _Row('Readings from', originLabel(reading?.dataOrigin)),
                    const SizedBox(height: 8),
                  ],
                ),
              ],
            ),
          ),
          if (reading?.dataOrigin == 'simulated')
            const Padding(
              padding: EdgeInsets.only(top: 10),
              child: Text(
                'In this research demonstration your readings come from a wearable simulator, '
                'not from a sensor worn on the body.',
                key: Key('simulated-note'),
                style: TextStyle(fontSize: 14, color: HG.navyMuted, height: 1.4),
              ),
            ),
        ],
        const SectionTitle('About this research'),
        const ResearchNotice(),
        const SizedBox(height: 8),
        Card(
          clipBehavior: Clip.antiAlias,
          child: ExpansionTile(
            key: const Key('research-more'),
            title: const Text(
              'How the heart recording check works',
              style: TextStyle(fontSize: 15.5, fontWeight: FontWeight.w600),
            ),
            childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
            children: const [
              Text(
                'The check uses research computer models trained on a public collection of ECG recordings '
                '(PTB-XL). They look for heart-wave patterns that were linked to past heart attacks in that '
                'collection. They are experimental, have not been tested for medical use and do not predict '
                'future heart attacks. When a recording is flagged, a clinician is asked to look at it.',
                style: TextStyle(fontSize: 14.5, height: 1.45),
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        OutlinedButton.icon(
          onPressed: () {
            context.read<BackendHealthController>().refresh();
            Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const SystemStatusScreen()));
          },
          icon: const Icon(Icons.dns_outlined),
          label: const Text('Service status'),
        ),
        const SizedBox(height: 10),
        FilledButton.icon(
          key: const Key('logout'),
          style: FilledButton.styleFrom(backgroundColor: HG.navy, minimumSize: const Size.fromHeight(52)),
          onPressed: () => context.read<SessionController>().signOut(),
          icon: const Icon(Icons.logout),
          label: const Text('Sign out'),
        ),
      ],
    );
  }
}

class _Row extends StatelessWidget {
  const _Row(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
      child: Row(
        children: [
          Expanded(
            child: Text(label, style: const TextStyle(color: HG.navyMuted, fontSize: 15)),
          ),
          const SizedBox(width: 8),
          Flexible(
            child: Text(
              value,
              textAlign: TextAlign.right,
              style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
            ),
          ),
        ],
      ),
    );
  }
}
