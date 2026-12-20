import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/patient_data.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';

/// Opens a full-screen form, keeping the signed-in patient's data controller available.
Future<void> _openPage(BuildContext context, String title, Widget body) {
  final data = context.read<PatientDataController>();
  return Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => ChangeNotifierProvider<PatientDataController>.value(
        value: data,
        child: Scaffold(
          appBar: AppBar(title: Text(title)),
          body: Center(
            child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 640), child: body),
          ),
        ),
      ),
    ),
  );
}

Future<void> openSymptomPage(BuildContext context) => _openPage(context, 'Report a symptom', const SymptomForm());

Future<void> openWeightPage(BuildContext context) => _openPage(context, 'Record my weight', const WeightForm());

class ReportScreen extends StatelessWidget {
  const ReportScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    return RefreshIndicator(
      onRefresh: () => Future.wait([data.loadSymptoms(), data.loadWeights()]),
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          const Text(
            'What would you like to tell your care team?',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: HG.navy),
          ),
          const SizedBox(height: 12),
          _ActionTile(
            key: const Key('report-symptom-open'),
            icon: Icons.healing_outlined,
            title: 'Report a symptom',
            subtitle: 'Chest discomfort, breathlessness, dizziness and more',
            onTap: () => openSymptomPage(context),
          ),
          const SizedBox(height: 10),
          _ActionTile(
            key: const Key('report-weight-open'),
            icon: Icons.monitor_weight_outlined,
            title: 'Record my weight',
            subtitle: 'Weigh yourself at the same time each day if you can',
            onTap: () => openWeightPage(context),
          ),
          const SizedBox(height: 12),
          const _EmergencyNote(),
          const SectionTitle('My symptom reports'),
          _SymptomHistory(data: data),
          const SectionTitle('My weight entries'),
          _WeightHistory(data: data),
        ],
      ),
    );
  }
}

class _ActionTile extends StatelessWidget {
  const _ActionTile({super.key, required this.icon, required this.title, required this.subtitle, required this.onTap});

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: 76),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(color: HG.tealSoft, borderRadius: BorderRadius.circular(14)),
                  child: Icon(icon, color: HG.teal, size: 28),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: HG.navy),
                      ),
                      const SizedBox(height: 2),
                      Text(subtitle, style: const TextStyle(fontSize: 14, color: HG.navyMuted)),
                    ],
                  ),
                ),
                const Icon(Icons.chevron_right, color: HG.navyMuted, size: 28),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _EmergencyNote extends StatelessWidget {
  const _EmergencyNote();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: HG.redSoft, borderRadius: BorderRadius.circular(12)),
      child: const Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.emergency_outlined, color: HG.red, size: 22),
          SizedBox(width: 8),
          Expanded(
            child: Text(
              'For severe or ongoing chest pain, call emergency services now. '
              'Messages in this app are not monitored around the clock.',
              style: TextStyle(color: HG.red, fontSize: 14.5, fontWeight: FontWeight.w600, height: 1.4),
            ),
          ),
        ],
      ),
    );
  }
}

/// Shown after a successful submission. Sent is not the same as reviewed.
class _Confirmation extends StatelessWidget {
  const _Confirmation({required this.title, required this.lines, required this.onAnother, required this.anotherLabel});

  final String title;
  final List<String> lines;
  final VoidCallback onAnother;
  final String anotherLabel;

  @override
  Widget build(BuildContext context) {
    return ListView(
      key: const Key('submission-confirmation'),
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              children: [
                Semantics(
                  liveRegion: true,
                  child: Column(
                    children: [
                      const Icon(Icons.check_circle, color: HG.green, size: 56),
                      const SizedBox(height: 10),
                      Text(
                        title,
                        textAlign: TextAlign.center,
                        style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: HG.navy),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                for (final l in lines)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Text(l, textAlign: TextAlign.center, style: const TextStyle(fontSize: 16, height: 1.4)),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),
        FilledButton(
          key: const Key('confirmation-done'),
          onPressed: () => Navigator.of(context).maybePop(),
          child: const Text('Done'),
        ),
        const SizedBox(height: 10),
        OutlinedButton(onPressed: onAnother, child: Text(anotherLabel)),
      ],
    );
  }
}

class SymptomForm extends StatefulWidget {
  const SymptomForm({super.key});

  @override
  State<SymptomForm> createState() => _SymptomFormState();
}

class _SymptomFormState extends State<SymptomForm> {
  String? _code;
  SymptomSeverity? _severity;
  final _notes = TextEditingController();
  bool _busy = false;
  String? _error;
  ({String code, SymptomSeverity severity})? _sent;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy) return;
    if (_code == null || _severity == null) {
      setState(
        () => _error = _code == null
            ? 'Please choose the symptom you are experiencing.'
            : 'Please choose how strong the symptom is.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final code = _code!;
    final severity = _severity!;
    final err = await context.read<PatientDataController>().submitSymptom(code, severity, _notes.text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = err == null ? null : 'Your report could not be sent: $err Please try again.';
      if (err == null) {
        _sent = (code: code, severity: severity);
        _code = null;
        _severity = null;
        _notes.clear();
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final sent = _sent;
    if (sent != null) {
      return _Confirmation(
        title: 'Your symptom report has been sent',
        lines: [
          '${symptomLabel(sent.code)} · ${sent.severity.label}',
          'Your care team will see it in their monitoring dashboard. It may not have been reviewed yet.',
          'If your symptoms get worse, contact your care team or emergency services.',
        ],
        anotherLabel: 'Report another symptom',
        onAnother: () => setState(() => _sent = null),
      );
    }
    final urgent = _code == 'chest_pain' || _severity == SymptomSeverity.severe;
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
      children: [
        const _StepLabel(number: 1, text: 'What are you feeling?'),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final e in symptomOptions.entries)
              ChoiceChip(
                key: Key('symptom-${e.key}'),
                label: Text(e.value, style: const TextStyle(fontSize: 15.5)),
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
                selected: _code == e.key,
                onSelected: _busy ? null : (_) => setState(() => _code = e.key),
              ),
          ],
        ),
        const SizedBox(height: 22),
        const _StepLabel(number: 2, text: 'How strong is it?'),
        const SizedBox(height: 8),
        for (final s in SymptomSeverity.values)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: _SeverityOption(
              severity: s,
              selected: _severity == s,
              onTap: _busy ? null : () => setState(() => _severity = s),
            ),
          ),
        const SizedBox(height: 14),
        const _StepLabel(number: 3, text: 'Anything else? (optional)'),
        const SizedBox(height: 8),
        TextField(
          key: const Key('symptom-notes'),
          controller: _notes,
          enabled: !_busy,
          maxLines: 3,
          maxLength: 500,
          style: const TextStyle(fontSize: 16),
          decoration: const InputDecoration(labelText: 'Notes', hintText: 'When did it start? What were you doing?'),
        ),
        if (urgent) ...[const _EmergencyNote(), const SizedBox(height: 12)],
        if (_error != null) ...[
          Semantics(
            liveRegion: true,
            child: Text(
              _error!,
              key: const Key('symptom-error'),
              style: const TextStyle(color: HG.red, fontSize: 15, fontWeight: FontWeight.w600),
            ),
          ),
          const SizedBox(height: 10),
        ],
        FilledButton.icon(
          key: const Key('symptom-submit'),
          style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56)),
          onPressed: _busy ? null : _submit,
          icon: _busy
              ? const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                )
              : const Icon(Icons.send_outlined),
          label: Text(_busy ? 'Sending…' : 'Send to my care team'),
        ),
      ],
    );
  }
}

class _StepLabel extends StatelessWidget {
  const _StepLabel({required this.number, required this.text});

  final int number;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      header: true,
      child: Row(
        children: [
          CircleAvatar(
            radius: 14,
            backgroundColor: HG.tealSoft,
            child: Text(
              '$number',
              style: const TextStyle(color: HG.teal, fontWeight: FontWeight.w800),
            ),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(text, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
          ),
        ],
      ),
    );
  }
}

const _severityHelp = {
  SymptomSeverity.mild: 'Noticeable, but I can carry on as normal',
  SymptomSeverity.moderate: 'It is affecting what I can do',
  SymptomSeverity.severe: 'It is very strong or will not go away',
};

class _SeverityOption extends StatelessWidget {
  const _SeverityOption({required this.severity, required this.selected, required this.onTap});

  final SymptomSeverity severity;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      selected: selected,
      inMutuallyExclusiveGroup: true,
      button: true,
      child: Material(
        color: selected ? HG.tealSoft : Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: selected ? HG.teal : HG.border, width: selected ? 2 : 1),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 60),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              child: Row(
                children: [
                  Icon(
                    selected ? Icons.radio_button_checked : Icons.radio_button_unchecked,
                    color: selected ? HG.teal : HG.navyMuted,
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(severity.label, style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w700)),
                        Text(_severityHelp[severity]!, style: const TextStyle(fontSize: 14, color: HG.navyMuted)),
                      ],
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

/// Validates a weight entry against the backend's accepted range (20–400 kg).
String? validateWeight(String? raw) {
  final v = double.tryParse((raw ?? '').trim().replaceAll(',', '.'));
  if (v == null) return 'Enter your weight in kilograms, e.g. 72.4';
  if (v < 20 || v > 400) return 'Weight must be between 20 and 400 kg.';
  return null;
}

class WeightForm extends StatefulWidget {
  const WeightForm({super.key});

  @override
  State<WeightForm> createState() => _WeightFormState();
}

class _WeightFormState extends State<WeightForm> {
  final _form = GlobalKey<FormState>();
  final _kg = TextEditingController();
  bool _busy = false;
  String? _error;
  double? _saved;

  @override
  void dispose() {
    _kg.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy) return;
    if (!(_form.currentState?.validate() ?? false)) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    final kg = double.parse(_kg.text.trim().replaceAll(',', '.'));
    final err = await context.read<PatientDataController>().submitWeight(kg);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = err == null ? null : 'Your weight could not be saved: $err Please try again.';
      if (err == null) {
        _saved = kg;
        _kg.clear();
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final saved = _saved;
    if (saved != null) {
      return _Confirmation(
        title: 'Your weight has been saved',
        lines: [
          '${saved.toStringAsFixed(1)} kg recorded ${fmtFriendly(DateTime.now())}',
          'Your care team can see your weight history. It may not have been reviewed yet.',
        ],
        anotherLabel: 'Record another weight',
        onAnother: () => setState(() => _saved = null),
      );
    }
    final latest = context.watch<PatientDataController>().weights?.firstOrNull;
    return Form(
      key: _form,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
        children: [
          const Text(
            'Weigh yourself without shoes, ideally at the same time each morning.',
            style: TextStyle(fontSize: 15.5, height: 1.4),
          ),
          if (latest != null) ...[
            const SizedBox(height: 6),
            Text(
              'Last entry: ${latest.weightKg.toStringAsFixed(1)} kg · ${fmtFriendly(latest.measuredAt)}',
              style: const TextStyle(fontSize: 14.5, color: HG.navyMuted),
            ),
          ],
          const SizedBox(height: 16),
          TextFormField(
            key: const Key('weight-input'),
            controller: _kg,
            enabled: !_busy,
            autofocus: true,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
            style: const TextStyle(fontSize: 28, fontWeight: FontWeight.w700),
            decoration: const InputDecoration(
              labelText: 'Weight in kilograms',
              suffixText: 'kg',
              prefixIcon: Icon(Icons.monitor_weight_outlined),
              errorStyle: TextStyle(fontSize: 14.5),
            ),
            validator: validateWeight,
            onFieldSubmitted: (_) => _submit(),
          ),
          if (_error != null) ...[
            const SizedBox(height: 10),
            Semantics(
              liveRegion: true,
              child: Text(
                _error!,
                style: const TextStyle(color: HG.red, fontSize: 15, fontWeight: FontWeight.w600),
              ),
            ),
          ],
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const Key('weight-submit'),
            style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(56)),
            onPressed: _busy ? null : _submit,
            icon: const Icon(Icons.save_outlined),
            label: Text(_busy ? 'Saving…' : 'Save weight'),
          ),
        ],
      ),
    );
  }
}

class _SymptomHistory extends StatelessWidget {
  const _SymptomHistory({required this.data});

  final PatientDataController data;

  @override
  Widget build(BuildContext context) {
    if (data.symptomsError != null) return ErrorPanel(data.symptomsError!, onRetry: data.loadSymptoms);
    final items = data.symptoms;
    if (items == null) return const Center(child: CircularProgressIndicator());
    if (items.isEmpty) return const EmptyPanel('You have not reported any symptoms yet.', icon: Icons.healing_outlined);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Padding(
          padding: EdgeInsets.only(bottom: 8),
          child: Text(
            'Sent to your care team. A report may not have been reviewed yet.',
            style: TextStyle(fontSize: 14, color: HG.navyMuted),
          ),
        ),
        Card(
          child: Column(
            children: [
              for (final s in items.take(10))
                ListTile(
                  minVerticalPadding: 10,
                  leading: const Icon(Icons.healing_outlined, color: HG.teal),
                  title: Text(
                    symptomLabel(s.code),
                    style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15.5),
                  ),
                  subtitle: Text(
                    [fmtFriendly(s.reportedAt), if (s.notes != null) s.notes!].join(' · '),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 14),
                  ),
                  trailing: s.severity == null
                      ? null
                      : Pill(
                          s.severity!.label,
                          fg: s.severity == SymptomSeverity.severe
                              ? HG.red
                              : s.severity == SymptomSeverity.moderate
                              ? HG.amber
                              : HG.navyMuted,
                          bg: s.severity == SymptomSeverity.severe
                              ? HG.redSoft
                              : s.severity == SymptomSeverity.moderate
                              ? HG.amberSoft
                              : HG.slateSoft,
                        ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _WeightHistory extends StatelessWidget {
  const _WeightHistory({required this.data});

  final PatientDataController data;

  @override
  Widget build(BuildContext context) {
    if (data.weightsError != null) return ErrorPanel(data.weightsError!, onRetry: data.loadWeights);
    final items = data.weights;
    if (items == null) return const Center(child: CircularProgressIndicator());
    if (items.isEmpty) return const EmptyPanel('No weight entries yet.', icon: Icons.monitor_weight_outlined);
    return Card(
      child: Column(
        children: [
          for (final w in items.take(10))
            ListTile(
              leading: const Icon(Icons.monitor_weight_outlined, color: HG.teal),
              title: Text(
                '${w.weightKg.toStringAsFixed(1)} kg',
                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15.5),
              ),
              subtitle: Text(fmtFriendly(w.measuredAt), style: const TextStyle(fontSize: 14)),
            ),
        ],
      ),
    );
  }
}
