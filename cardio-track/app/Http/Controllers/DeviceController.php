<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class DeviceController extends Controller
{
    public function __construct(private readonly CardioMonSession $api) {}

    public function index(): View
    {
        $result = $this->api->get('/devices');
        $patients = collect($this->api->get('/patients', ['per_page' => 100])->items())->keyBy('patient_id');
        $latest = $patients->map(fn ($p) => $this->api->get('/patients/'.$p['patient_id'].'/telemetry/latest')->data);

        return view('devices.index', [
            'devices' => $result->items(),
            'patients' => $patients,
            'latest' => $latest,
            'error' => $result->ok ? null : $result->error,
        ]);
    }

    public function store(Request $request): RedirectResponse
    {
        $data = $request->validate([
            'device_id' => ['required', 'string', 'max:64', 'regex:/^[A-Za-z0-9\-_]+$/'],
            'name' => ['nullable', 'string', 'max:100'],
            'device_type' => ['required', 'in:wearable_prototype,simulator'],
        ]);
        $physical = $data['device_type'] === 'wearable_prototype';
        $result = $this->api->post('/devices', $data + [
            'is_simulated' => ! $physical,
            'data_source' => $physical ? 'physical_sensor' : 'simulated',
        ]);

        return back()->with($result->ok ? 'status' : 'error', $result->ok ? 'Device registered.' : $result->error);
    }
}
