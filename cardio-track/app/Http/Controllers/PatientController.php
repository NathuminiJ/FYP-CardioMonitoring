<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use App\Support\Display;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class PatientController extends Controller
{
    public function __construct(private readonly CardioMonSession $api) {}

    public function index(Request $request): View
    {
        $filters = array_filter([
            'search' => $request->string('search')->trim()->limit(100, '')->toString(),
            'status' => $request->string('status')->toString(),
        ]);
        $result = $this->api->get('/patients', $filters + ['per_page' => 100]);
        $devices = collect($this->api->get('/devices')->items())->groupBy('assigned_patient_id');
        $review = $request->string('review')->toString();
        $rows = collect($result->items())->map(function ($p) {
            $monitoring = $this->api->get('/patients/'.$p['patient_id'].'/monitoring')->data ?: null;

            return $p + ['_monitoring' => $monitoring, '_triage' => Display::triage($monitoring)];
        });
        if ($review === 'needs_review') {
            $rows = $rows->filter(fn ($p) => $p['_triage']['rank'] <= 2);
        }

        return view('patients.index', [
            'patients' => $rows->values()->all(),
            'review' => $review,
            'devicesByPatient' => $devices,
            'filters' => $filters,
            'error' => $result->ok ? null : $result->error,
        ]);
    }

    public function create(): View
    {
        return view('patients.form', ['patient' => null]);
    }

    public function store(Request $request): RedirectResponse
    {
        $data = $this->validated($request, true);
        $result = $this->api->post('/patients', $data);
        if (! $result->ok) {
            return back()->withInput()->withErrors(['form' => $result->error]);
        }

        return redirect()->route('patients.show', $result->data['patient_id'])->with('status', 'Patient registered.');
    }

    public function show(string $patient): View
    {
        $profile = $this->api->get("/patients/{$patient}");
        abort_if(in_array($profile->status, [403, 404], true), 404);

        $monitoring = $this->api->get("/patients/{$patient}/monitoring")->data;
        $modelResult = ! empty($monitoring['latest_model_result']['prediction_id']) ? $monitoring['latest_model_result'] : null;
        $prediction = $modelResult ? $this->api->get('/predictions/'.$modelResult['prediction_id'])->data : null;
        $shap = ! empty($modelResult['shap_explanation_id'])
            ? $this->api->get('/explanations/'.$modelResult['shap_explanation_id'])->data
            : null;
        $limeRef = session("lime.{$patient}");
        $lime = ($limeRef && $modelResult && $limeRef['prediction_id'] === $modelResult['prediction_id'])
            ? $this->api->get('/explanations/'.$limeRef['explanation_id'])->data
            : null;

        return view('patients.show', [
            'patientId' => $patient,
            'patient' => $profile->data,
            'error' => $profile->ok ? null : $profile->error,
            'monitoring' => $monitoring,
            'modelResult' => $modelResult,
            'prediction' => $prediction,
            'shap' => $shap,
            'lime' => $lime,
            'symptoms' => $this->api->get("/patients/{$patient}/symptoms")->items(),
            'weights' => $this->api->get("/patients/{$patient}/weights")->items(),
            'predictions' => $this->api->get("/patients/{$patient}/predictions")->items(),
            'alerts' => collect($this->api->get('/alerts')->items())->where('patient_id', $patient)->take(10)->values(),
            'devices' => $this->api->get('/devices')->items(),
            'pollSeconds' => (int) config('cardiomon.poll_seconds', 5),
        ]);
    }

    public function edit(string $patient): View
    {
        $profile = $this->api->get("/patients/{$patient}");
        abort_unless($profile->ok, 404);

        return view('patients.form', ['patient' => $profile->data]);
    }

    public function update(Request $request, string $patient): RedirectResponse
    {
        $data = $this->validated($request, false);
        $result = $this->api->patch("/patients/{$patient}", $data);
        if (! $result->ok) {
            return back()->withInput()->withErrors(['form' => $result->error]);
        }

        return redirect()->route('patients.show', $patient)->with('status', 'Patient details updated.');
    }

    public function assignDevice(Request $request, string $patient): RedirectResponse
    {
        $data = $request->validate(['device_id' => ['required', 'string', 'max:64']]);
        $result = $this->api->post('/devices/'.rawurlencode($data['device_id']).'/assign', ['patient_id' => $patient]);

        return back()->with($result->ok ? 'status' : 'error', $result->ok ? 'Device assigned.' : $result->error);
    }

    /** @return array<string, mixed> */
    private function validated(Request $request, bool $creating): array
    {
        $rules = [
            'given_name' => ['required', 'string', 'max:100'],
            'family_name' => ['required', 'string', 'max:100'],
            'sex' => ['nullable', 'in:female,male,other,unknown'],
            'contact_phone' => ['nullable', 'string', 'max:40'],
            'clinical_notes' => ['nullable', 'string', 'max:2000'],
        ];
        if ($creating) {
            $rules['display_code'] = ['required', 'string', 'max:40', 'regex:/^[A-Za-z0-9\-]+$/'];
        } else {
            $rules['monitoring_status'] = ['required', 'in:active,discharged_from_monitoring,withdrawn'];
        }

        return $request->validate($rules);
    }
}
