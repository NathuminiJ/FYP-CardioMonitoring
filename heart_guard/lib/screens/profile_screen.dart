import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/backend_health_controller.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';
import 'home_screen.dart' show connectionState;
import 'system_status_screen.dart';

const _sensorLabels = {
  'heart_rate': 'Heart rate (MAX30102)',
  'spo2': 'Blood oxygen (MAX30102)',
  'skin_temperature': 'Skin temperature (DS18B20)',
  'movement_index': 'Movement (MPU6050)',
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
        const SectionTitle('Your profile'),
        Card(
          child: Column(children: [
            ListTile(
              leading: CircleAvatar(
                backgroundColor: HG.tealSoft,
                child: Text(
                  (user?.name.isNotEmpty ?? false) ? user!.name.characters.first.toUpperCase() : '?',
                  style: const TextStyle(color: HG.teal, fontWeight: FontWeight.w700),
                ),
              ),
              title: Text(user?.name ?? '', style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text(user?.email ?? ''),
            ),
            const Divider(height: 1),
            _Row('Monitoring code', profile?.displayCode ?? '—'),
            _Row('Monitoring status', titleCase(profile?.monitoringStatus)),
            _Row('Discharge date', profile?.dischargeDate ?? 'Not recorded'),
          ]),
        ),
        const SectionTitle('Wearable'),
        if (data.monitoringError != null)
          ErrorPanel('Wearable status is unavailable: ${data.monitoringError}', onRetry: data.loadMonitoring)
        else if (snap == null)
          const Center(child: CircularProgressIndicator())
        else if (snap.device == null)
          const EmptyPanel('No wearable is assigned to you yet. Your care team will set one up.',
              icon: Icons.watch_off_outlined)
        else
          Card(
            key: const Key('wearable-card'),
            child: Column(children: [
              _Row('Device', snap.device!.deviceId),
              _Row('Connection', connectionState(snap).label),
              _Row('Last heartbeat', fmtDateTime(snap.device!.lastSeenAt)),
              _Row('Battery', fmtNum(snap.device!.battery ?? reading?.battery, unit: '%')),
              _Row('Signal quality', titleCase(reading?.signalQuality)),
              _Row('Data source', originLabel(reading?.dataOrigin)),
              const Divider(height: 1),
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Text('Sensors', style: Theme.of(context).textTheme.titleSmall),
                ),
              ),
              if (reading == null || reading.sensors.isEmpty)
                const Padding(
                  padding: EdgeInsets.fromLTRB(16, 4, 16, 14),
                  child: Text('Sensor availability unavailable', style: TextStyle(color: HG.navyMuted)),
                )
              else
                for (final e in reading.sensors.entries)
                  ListTile(
                    dense: true,
                    leading: Icon(e.value ? Icons.check_circle : Icons.error_outline,
                        color: e.value ? HG.green : HG.amber, size: 20),
                    title: Text(_sensorLabels[e.key] ?? titleCase(e.key)),
                    trailing: Text(
                      e.value ? 'Available' : titleCase(reading.missingReasons[e.key] ?? 'Unavailable'),
                      style: TextStyle(color: e.value ? HG.green : HG.amber, fontSize: 12.5),
                    ),
                  ),
              if (reading?.dataOrigin == 'simulated')
                const Padding(
                  padding: EdgeInsets.fromLTRB(16, 0, 16, 14),
                  child: Text(
                    'These readings come from the wearable simulator used for this research demonstration, '
                    'not from a physical sensor worn on the body.',
                    style: TextStyle(fontSize: 12, color: HG.navyMuted),
                  ),
                ),
            ]),
          ),
        const SectionTitle('About this research'),
        const ResearchNotice(),
        const SizedBox(height: 8),
        const Text(
          'The ECG check uses machine-learning models trained on the public PTB-XL dataset to recognise '
          'ECG patterns associated with myocardial infarction. They are experimental, have not been clinically '
          'validated and do not predict future heart attacks.',
          style: TextStyle(fontSize: 12.5, color: HG.navyMuted, height: 1.4),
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
          style: FilledButton.styleFrom(backgroundColor: HG.navy),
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
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Row(children: [
        Expanded(child: Text(label, style: const TextStyle(color: HG.navyMuted))),
        Flexible(
          child: Text(value, textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600)),
        ),
      ]),
    );
  }
}
