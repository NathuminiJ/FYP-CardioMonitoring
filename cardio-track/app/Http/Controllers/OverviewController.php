<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use App\Support\Display;
use Illuminate\Contracts\View\View;

class OverviewController extends Controller
{
    public function __invoke(CardioMonSession $api): View
    {
        $summary = $api->get('/dashboard/summary');
        $patients = $api->get('/patients', ['per_page' => 100]);
        $alerts = $api->get('/alerts', ['status' => 'open']);
        $devices = $api->get('/devices');

        $patientIndex = collect($patients->items())->keyBy('patient_id');
        $monitoring = $patientIndex->map(fn ($p) => $api->get('/patients/'.$p['patient_id'].'/monitoring')->data)->filter();

        // Review queue: presentation-only ordering (see Display::triage); ties keep the most recent reading first.
        $queue = $patientIndex->map(fn ($p, $id) => [
            'patient' => $p,
            'monitoring' => $monitoring[$id] ?? null,
            'triage' => Display::triage($monitoring[$id] ?? null),
        ])->sortBy([
            fn ($a, $b) => $a['triage']['rank'] <=> $b['triage']['rank'],
            fn ($a, $b) => strcmp($b['monitoring']['latest_reading']['measured_at'] ?? '', $a['monitoring']['latest_reading']['measured_at'] ?? ''),
        ]);
        $counts = $queue->countBy(fn ($row) => $row['triage']['rank']);

        return view('overview', [
            'queue' => $queue,
            'counts' => ['high' => $counts[0] ?? 0, 'medium' => $counts[1] ?? 0, 'issues' => $counts[2] ?? 0, 'stable' => $counts[3] ?? 0],
            'error' => $summary->ok ? null : $summary->error,
            'totals' => $summary->data['totals'] ?? [],
            'patients' => $patientIndex,
            'monitoring' => $monitoring,
            'alerts' => array_slice($alerts->items(), 0, 6),
            'devices' => $devices->items(),
        ]);
    }
}
