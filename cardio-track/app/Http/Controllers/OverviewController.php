<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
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

        return view('overview', [
            'error' => $summary->ok ? null : $summary->error,
            'totals' => $summary->data['totals'] ?? [],
            'patients' => $patientIndex,
            'monitoring' => $monitoring,
            'alerts' => array_slice($alerts->items(), 0, 6),
            'devices' => $devices->items(),
        ]);
    }
}
