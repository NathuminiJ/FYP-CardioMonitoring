import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// Heart Guard palette: white surfaces, teal accent, deep-navy text.
abstract final class HG {
  static const navy = Color(0xFF0B1F3A);
  static const navyMuted = Color(0xFF475569);
  static const teal = Color(0xFF0F766E);
  static const tealSoft = Color(0xFFE6F4F2);
  static const surface = Color(0xFFF6F8FA);
  static const border = Color(0xFFE2E8F0);
  static const amber = Color(0xFFB45309);
  static const amberSoft = Color(0xFFFEF3C7);
  static const red = Color(0xFFB91C1C);
  static const redSoft = Color(0xFFFEE2E2);
  static const green = Color(0xFF15803D);
  static const greenSoft = Color(0xFFDCFCE7);
  static const slateSoft = Color(0xFFF1F5F9);

  static ThemeData theme() {
    final scheme = ColorScheme.fromSeed(seedColor: teal, primary: teal, onSurface: navy, surface: Colors.white);
    final base = ThemeData(colorScheme: scheme, scaffoldBackgroundColor: surface);
    return base.copyWith(
      textTheme: base.textTheme.apply(bodyColor: navy, displayColor: navy),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.white,
        foregroundColor: navy,
        elevation: 0,
        scrolledUnderElevation: 1,
        centerTitle: false,
        titleTextStyle: TextStyle(color: navy, fontSize: 19, fontWeight: FontWeight.w700),
      ),
      cardTheme: CardThemeData(
        color: Colors.white,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: const BorderSide(color: border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: const BorderSide(color: border),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size.fromHeight(48),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: Colors.white,
        indicatorColor: tealSoft,
        height: 72,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        labelTextStyle: WidgetStateProperty.all(
          const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: navy),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(minimumSize: const Size(48, 48), textStyle: const TextStyle(fontSize: 15)),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size.fromHeight(48),
          foregroundColor: navy,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
          textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
      ),
      expansionTileTheme: const ExpansionTileThemeData(
        shape: Border(),
        collapsedShape: Border(),
        tilePadding: EdgeInsets.symmetric(horizontal: 16),
        iconColor: navy,
        collapsedIconColor: navy,
      ),
    );
  }
}

String fmtNum(double? v, {int digits = 0, String unit = ''}) =>
    v == null ? 'Unavailable' : '${v.toStringAsFixed(digits)}$unit';

String fmtDateTime(DateTime? t) => t == null ? 'Unknown' : DateFormat('d MMM yyyy, HH:mm').format(t);

String fmtRelative(DateTime? t, {DateTime? now}) {
  if (t == null) return 'never';
  final d = (now ?? DateTime.now()).difference(t);
  if (d.inSeconds < 0) return 'just now';
  if (d.inSeconds < 60) return '${d.inSeconds} s ago';
  if (d.inMinutes < 60) return '${d.inMinutes} min ago';
  if (d.inHours < 24) return '${d.inHours} h ago';
  return DateFormat('d MMM, HH:mm').format(t);
}

/// Patient-readable time such as "Today, 14:05", "Yesterday, 09:12" or "3 Dec, 09:12".
String fmtFriendly(DateTime? t, {DateTime? now}) {
  if (t == null) return 'Unknown time';
  final n = now ?? DateTime.now();
  final today = DateTime(n.year, n.month, n.day);
  final day = DateTime(t.year, t.month, t.day);
  final hm = DateFormat('HH:mm').format(t);
  if (day == today) return 'Today, $hm';
  if (day == today.subtract(const Duration(days: 1))) return 'Yesterday, $hm';
  return '${DateFormat(t.year == n.year ? 'd MMM' : 'd MMM yyyy').format(t)}, $hm';
}

/// Plain-language reason for a missing reading (raw codes come from the wearable payload).
String missingReasonLabel(String? code) {
  if (code == null) return 'Not received';
  if (code == 'warming_up') return 'Sensor starting up';
  if (code.contains('disconnect')) return 'Sensor not connected';
  if (code == 'sensor_unavailable') return 'Sensor not available';
  if (code.contains('signal')) return 'Signal too weak';
  return 'Not received';
}

/// Maps backend monitoring alert titles to plain wording for patients. The backend message
/// remains available in full; unknown titles fall back to the backend text.
const patientAlertWording = <String, String>{
  'Experimental elevated ECG classification score':
      'A recent heart recording was shared with your care team to look at',
  'ECG insufficient for model interpretation': "A recent heart recording wasn't clear enough to check",
  'Physiological measurements missing': "Some readings weren't received from your wearable",
  'Monitoring data is stale': 'No new readings have arrived for a while',
  'Sensor availability lost': 'A sensor on your wearable stopped sending readings',
  'Device connectivity interruption': 'Your wearable lost its connection',
  'Device battery requires attention': 'Your wearable battery is low — please charge it',
  'Patient-reported symptom requires review': 'Your care team has been asked to look at a symptom you reported',
};

/// Turns a backend notification into a short plain-language headline.
String patientHeadline(String message) {
  final m = RegExp(r'^Research monitoring update \([^)]*\):\s*(.+?)\.(\s|$)').firstMatch(message);
  final title = m?.group(1)?.trim();
  if (title != null) return patientAlertWording[title] ?? title;
  return message.split('This is an experimental').first.trim();
}

String titleCase(String? s) {
  if (s == null || s.isEmpty) return 'Unavailable';
  final words = s.replaceAll('_', ' ').split(' ');
  return words.map((w) => w.isEmpty ? w : '${w[0].toUpperCase()}${w.substring(1)}').join(' ');
}

String originLabel(String? origin) => switch (origin) {
  'simulated' => 'Simulated telemetry',
  'physical_sensor' => 'Wearable sensor',
  'public_dataset' => 'Public dataset replay (PTB-XL)',
  'test_fixture' => 'Demonstration fixture',
  'manual_entry' => 'Entered manually',
  null => 'Unknown source',
  _ => titleCase(origin),
};

class Pill extends StatelessWidget {
  const Pill(this.text, {super.key, this.fg = HG.navyMuted, this.bg = HG.slateSoft, this.icon});

  final String text;
  final Color fg;
  final Color bg;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(99)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[Icon(icon, size: 15, color: fg), const SizedBox(width: 4)],
          Flexible(
            child: Text(
              text,
              style: TextStyle(color: fg, fontSize: 13, fontWeight: FontWeight.w600),
            ),
          ),
        ],
      ),
    );
  }
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key, this.trailing});

  final String text;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 20, bottom: 10),
      child: Row(
        children: [
          Expanded(
            child: Semantics(
              header: true,
              child: Text(
                text,
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: HG.navy),
              ),
            ),
          ),
          ?trailing,
        ],
      ),
    );
  }
}

/// Inline error panel with an optional retry action.
class ErrorPanel extends StatelessWidget {
  const ErrorPanel(this.message, {super.key, this.onRetry});

  final String message;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: HG.redSoft,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFFECACA)),
      ),
      child: Row(
        children: [
          const Icon(Icons.cloud_off_outlined, color: HG.red),
          const SizedBox(width: 10),
          Expanded(
            child: Text(message, style: const TextStyle(color: HG.red, fontSize: 15, height: 1.35)),
          ),
          if (onRetry != null) TextButton(onPressed: onRetry, child: const Text('Retry')),
        ],
      ),
    );
  }
}

class EmptyPanel extends StatelessWidget {
  const EmptyPanel(this.message, {super.key, this.icon = Icons.inbox_outlined});

  final String message;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 26, horizontal: 16),
        child: Column(
          children: [
            Icon(icon, color: HG.navyMuted.withValues(alpha: 0.6), size: 30),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(color: HG.navyMuted, fontSize: 15),
            ),
          ],
        ),
      ),
    );
  }
}

class ResearchNotice extends StatelessWidget {
  const ResearchNotice({super.key, this.compact = false});

  final bool compact;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: HG.amberSoft,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFFDE68A)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Icon(Icons.science_outlined, size: 18, color: HG.amber),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              compact
                  ? 'Research prototype · not a medical device. If you feel unwell, contact your care team or emergency services.'
                  : 'Heart Guard is a university research prototype, not a medical device. It does not diagnose '
                        'conditions or predict heart attacks. If you have chest pain or feel unwell, contact your care '
                        'team or emergency services immediately.',
              style: const TextStyle(color: Color(0xFF78350F), fontSize: 14, height: 1.4),
            ),
          ),
        ],
      ),
    );
  }
}
