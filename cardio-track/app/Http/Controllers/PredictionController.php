<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

/**
 * Runs the real analysis pipeline on a stored ECG recording:
 * frozen-model inference -> genuine SHAP -> versioned contextual monitoring review.
 * Nothing here computes or alters a score; all values come from the backend.
 */
class PredictionController extends Controller
{
    private const WEARABLE_MODEL = ['pathway' => 'B_single_lead', 'model_id' => 'B_single_lead__random_forest__v1'];

    public function __construct(private readonly CardioMonSession $api) {}

    public function analyse(Request $request, string $patient): RedirectResponse
    {
        $data = $request->validate(['recording_id' => ['required', 'string', 'max:64']]);

        $infer = $this->api->post('/ecg/'.rawurlencode($data['recording_id']).'/infer', self::WEARABLE_MODEL, 30);
        if (! $infer->ok) {
            return back()->with('error', 'Inference failed: '.$infer->error);
        }
        $prediction = $infer->data['prediction'];
        $steps = [sprintf('Frozen model %s scored the recording (%s ms).', $prediction['model_id'] ?? self::WEARABLE_MODEL['model_id'], $prediction['processing_duration_ms'] !== null ? round($prediction['processing_duration_ms'], 1) : 'n/a')];

        $explanationId = null;
        if (($prediction['status'] ?? null) === 'completed') {
            $shap = $this->api->post("/predictions/{$prediction['prediction_id']}/explanations", ['method' => 'SHAP'], 60);
            if ($shap->ok) {
                $explanationId = $shap->data['explanation_id'];
                $steps[] = 'Genuine SHAP explanation generated ('.($shap->data['status'] ?? 'unknown').').';
            } else {
                $steps[] = 'SHAP explanation failed: '.$shap->error;
            }
        } else {
            $steps[] = 'Prediction status is '.($prediction['status'] ?? 'unknown').'; no explanation generated.';
        }

        $review = $this->api->post('/contextual/review', array_filter([
            'patient_id' => $patient,
            'prediction_id' => $prediction['prediction_id'],
            'explanation_id' => $explanationId,
        ]), 15);
        if ($review->ok) {
            $count = count($review->data['alerts'] ?? []);
            $steps[] = $count > 0
                ? "Contextual monitoring policy raised or updated {$count} research alert(s)."
                : 'Contextual monitoring policy raised no alert for this context.';
        } else {
            $steps[] = 'Contextual review failed: '.$review->error;
        }

        session()->forget("lime.{$patient}");

        return redirect()->route('patients.show', $patient)->with('analysis', $steps)->withFragment('ai');
    }

    public function lime(Request $request, string $prediction): RedirectResponse
    {
        $data = $request->validate(['patient_id' => ['required', 'string', 'max:64']]);
        $lime = $this->api->post("/predictions/{$prediction}/explanations", ['method' => 'LIME'], 120);
        if (! $lime->ok) {
            return back()->with('error', 'LIME explanation failed: '.$lime->error);
        }
        session()->put("lime.{$data['patient_id']}", ['prediction_id' => $prediction, 'explanation_id' => $lime->data['explanation_id']]);

        return redirect()->route('patients.show', $data['patient_id'])->with('status', 'LIME explanation generated.')->withFragment('xai');
    }

    public function index(): View
    {
        $patients = collect($this->api->get('/patients', ['per_page' => 100])->items());
        $rows = $patients->map(function ($p) {
            $m = $this->api->get('/patients/'.$p['patient_id'].'/monitoring')->data;

            return ['patient' => $p, 'model' => ! empty($m['latest_model_result']['prediction_id']) ? $m['latest_model_result'] : null];
        });

        return view('explainability', ['rows' => $rows]);
    }
}
