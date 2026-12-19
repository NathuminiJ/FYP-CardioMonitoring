<?php

namespace App\Http\Controllers;

use Illuminate\Contracts\View\View;
use Symfony\Component\HttpFoundation\BinaryFileResponse;

/** Read-only presentation of the generated Phase 4/5 research results. No values are recomputed. */
class ResearchController extends Controller
{
    public function index(): View
    {
        $root = rtrim((string) config('cardiomon.results_path'), '/');
        $comparison = $this->json("{$root}/metrics/phase4/model_comparison.json");
        $manifest = $this->json("{$root}/metrics/phase4/experiment_manifest.json");
        $benchmark = $this->json("{$root}/metrics/phase5/explanation_benchmark.json");
        $selected = [
            $manifest['selected_artifact_aliases']['selected_clinical']['model_id'] ?? null,
            $manifest['selected_artifact_aliases']['selected_wearable']['model_id'] ?? null,
        ];

        $figures = [];
        foreach (['phase4', 'phase5'] as $phase) {
            foreach (glob("{$root}/figures/{$phase}/*.png") ?: [] as $file) {
                $figures[$phase][] = basename($file);
            }
        }

        return view('research', [
            'available' => $comparison !== null,
            'experimentId' => $comparison['experiment_id'] ?? ($manifest['experiment_id'] ?? null),
            'models' => $comparison['models'] ?? [],
            'selected' => array_filter($selected),
            'selectionRule' => $manifest['model_selection']['rule'] ?? null,
            'agreement' => $this->csv("{$root}/metrics/phase5/explanation_agreement.csv"),
            'fidelity' => $this->csv("{$root}/metrics/phase5/explanation_fidelity.csv"),
            'benchmark' => $benchmark,
            'figures' => $figures,
        ]);
    }

    public function figure(string $phase, string $file): BinaryFileResponse
    {
        $path = rtrim((string) config('cardiomon.results_path'), '/')."/figures/{$phase}/".basename($file);
        abort_unless(is_file($path), 404);

        return response()->file($path, ['Content-Type' => 'image/png', 'Cache-Control' => 'private, max-age=600']);
    }

    /** @return array<string, mixed>|null */
    private function json(string $path): ?array
    {
        if (! is_file($path)) {
            return null;
        }
        $data = json_decode((string) file_get_contents($path), true);

        return is_array($data) ? $data : null;
    }

    /** @return array<int, array<string, string>> */
    private function csv(string $path): array
    {
        if (! is_file($path) || ! ($h = fopen($path, 'r'))) {
            return [];
        }
        $header = fgetcsv($h, escape: '\\');
        $rows = [];
        while ($header && ($row = fgetcsv($h, escape: '\\')) !== false) {
            if (count($row) === count($header)) {
                $rows[] = array_combine($header, $row);
            }
        }
        fclose($h);

        return $rows;
    }
}
