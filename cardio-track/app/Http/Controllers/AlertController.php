<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class AlertController extends Controller
{
    public function __construct(private readonly CardioMonSession $api) {}

    public function index(Request $request): View
    {
        $status = in_array($request->query('status'), ['open', 'acknowledged', 'resolved'], true) ? $request->query('status') : null;
        $result = $this->api->get('/alerts', array_filter(['status' => $status]));
        $patients = collect($this->api->get('/patients', ['per_page' => 100])->items())->keyBy('patient_id');
        $alerts = collect($result->items());
        $selected = $request->query('alert');
        $history = $selected ? $this->api->get('/alerts/'.rawurlencode($selected).'/history') : null;

        return view('alerts.index', [
            'alerts' => $alerts,
            'patients' => $patients,
            'status' => $status,
            'selected' => $selected ? $alerts->firstWhere('id', $selected) : null,
            'history' => $history?->data,
            'error' => $result->ok ? null : $result->error,
        ]);
    }

    public function acknowledge(string $alert): RedirectResponse
    {
        $result = $this->api->post('/alerts/'.rawurlencode($alert).'/acknowledge');

        return back()->with($result->ok ? 'status' : 'error', $result->ok ? 'Alert acknowledged.' : $result->error);
    }

    public function resolve(Request $request, string $alert): RedirectResponse
    {
        $data = $request->validate(['notes' => ['required', 'string', 'min:3', 'max:1000']]);
        $result = $this->api->post('/alerts/'.rawurlencode($alert).'/resolve', ['notes' => $data['notes']]);

        return back()->with($result->ok ? 'status' : 'error', $result->ok ? 'Alert resolved with notes.' : $result->error);
    }
}
