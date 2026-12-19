import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/patient_data.dart';
import '../state/patient_controllers.dart';
import '../ui/theme.dart';

class ReportScreen extends StatelessWidget {
  const ReportScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final data = context.watch<PatientDataController>();
    return RefreshIndicator(
      onRefresh: () => Future.wait([data.loadSymptoms(), data.loadWeights()]),
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
        children: [
          const SectionTitle('Report a symptom'),
          const SymptomForm(),
          const SectionTitle('Recent symptom reports'),
          _SymptomHistory(data: data),
          const SectionTitle('Record your weight'),
          const WeightForm(),
          const SectionTitle('Weight history'),
          _WeightHistory(data: data),
        ],
      ),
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
  SymptomSeverity _severity = SymptomSeverity.mild;
  final _notes = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy) return;
    if (_code == null) {
      setState(() => _error = 'Choose the symptom you are experiencing.');
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final err = await context.read<PatientDataController>().submitSymptom(_code!, _severity, _notes.text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = err;
      if (err == null) {
        _code = null;
        _severity = SymptomSeverity.mild;
        _notes.clear();
      }
    });
    if (err == null) {
      messenger.showSnackBar(const SnackBar(
        content: Text('Symptom sent to your care team.'),
        behavior: SnackBarBehavior.floating,
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('What are you feeling?', style: TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final e in symptomOptions.entries)
                  ChoiceChip(
                    key: Key('symptom-${e.key}'),
                    label: Text(e.value),
                    selected: _code == e.key,
                    onSelected: _busy ? null : (_) => setState(() => _code = e.key),
                  ),
              ],
            ),
            const SizedBox(height: 16),
            const Text('How severe is it?', style: TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            SegmentedButton<SymptomSeverity>(
              segments: [
                for (final s in SymptomSeverity.values) ButtonSegment(value: s, label: Text(s.label)),
              ],
              selected: {_severity},
              onSelectionChanged: _busy ? null : (v) => setState(() => _severity = v.first),
            ),
            const SizedBox(height: 16),
            TextField(
              key: const Key('symptom-notes'),
              controller: _notes,
              enabled: !_busy,
              maxLines: 3,
              maxLength: 500,
              decoration: const InputDecoration(
                labelText: 'Notes (optional)',
                hintText: 'When did it start? What were you doing?',
              ),
            ),
            if (_error != null) ...[
              Text(_error!, style: const TextStyle(color: HG.red)),
              const SizedBox(height: 8),
            ],
            if (_code == 'chest_pain' || _severity == SymptomSeverity.severe) ...[
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(color: HG.redSoft, borderRadius: BorderRadius.circular(10)),
                child: const Text(
                  'If you have severe or ongoing chest pain, call emergency services now. '
                  'Do not wait for a response through this app.',
                  style: TextStyle(color: HG.red, fontSize: 13, fontWeight: FontWeight.w600),
                ),
              ),
              const SizedBox(height: 10),
            ],
            FilledButton.icon(
              key: const Key('symptom-submit'),
              onPressed: _busy ? null : _submit,
              icon: _busy
                  ? const SizedBox(
                      width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.send_outlined),
              label: const Text('Send symptom report'),
            ),
          ],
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
    final messenger = ScaffoldMessenger.of(context);
    final kg = double.parse(_kg.text.trim().replaceAll(',', '.'));
    final err = await context.read<PatientDataController>().submitWeight(kg);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = err;
      if (err == null) _kg.clear();
    });
    if (err == null) {
      messenger.showSnackBar(SnackBar(
        content: Text('Weight ${kg.toStringAsFixed(1)} kg recorded.'),
        behavior: SnackBarBehavior.floating,
      ));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _form,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextFormField(
                key: const Key('weight-input'),
                controller: _kg,
                enabled: !_busy,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]'))],
                decoration: const InputDecoration(
                  labelText: 'Weight',
                  suffixText: 'kg',
                  prefixIcon: Icon(Icons.monitor_weight_outlined),
                ),
                validator: validateWeight,
                onFieldSubmitted: (_) => _submit(),
              ),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(_error!, style: const TextStyle(color: HG.red)),
              ],
              const SizedBox(height: 12),
              FilledButton.icon(
                key: const Key('weight-submit'),
                onPressed: _busy ? null : _submit,
                icon: const Icon(Icons.save_outlined),
                label: const Text('Save weight'),
              ),
            ],
          ),
        ),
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
    if (items.isEmpty) return const EmptyPanel('No symptoms reported yet.', icon: Icons.healing_outlined);
    return Card(
      child: Column(
        children: [
          for (final s in items.take(10))
            ListTile(
              leading: const Icon(Icons.healing_outlined, color: HG.teal),
              title: Text(symptomLabel(s.code), style: const TextStyle(fontWeight: FontWeight.w600)),
              subtitle: Text(
                [fmtDateTime(s.reportedAt), if (s.notes != null) s.notes!].join(' · '),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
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
              dense: true,
              leading: const Icon(Icons.monitor_weight_outlined, color: HG.teal),
              title: Text('${w.weightKg.toStringAsFixed(1)} kg', style: const TextStyle(fontWeight: FontWeight.w600)),
              subtitle: Text(fmtDateTime(w.measuredAt)),
            ),
        ],
      ),
    );
  }
}
