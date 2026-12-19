<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use Illuminate\Http\JsonResponse;

/**
 * Authenticated JSON endpoints polled by Chart.js views. They proxy the backend so the
 * JWT never reaches the browser. ECG samples are returned exactly as stored.
 */
class LiveDataController extends Controller
{
    public function __construct(private readonly CardioMonSession $api) {}

    public function patient(string $patient): JsonResponse
    {
        $monitoring = $this->api->get("/patients/{$patient}/monitoring");
        if (! $monitoring->ok) {
            return response()->json(['ok' => false, 'error' => $monitoring->error], $monitoring->status && $monitoring->status < 500 ? $monitoring->status : 503);
        }
        $telemetry = $this->api->get("/patients/{$patient}/telemetry", ['per_page' => 120]);
        $ecg = $this->api->get("/patients/{$patient}/ecg", ['limit' => 20]);

        return response()->json([
            'ok' => true,
            'fetched_at' => now()->toIso8601String(),
            'monitoring' => $monitoring->data,
            'telemetry' => array_reverse($telemetry->items()),
            'ecg_recordings' => $ecg->items(),
        ]);
    }

    public function ecg(string $recording): JsonResponse
    {
        $result = $this->api->get('/ecg/'.rawurlencode($recording));
        if (! $result->ok) {
            return response()->json(['ok' => false, 'error' => $result->error], $result->status && $result->status < 500 ? $result->status : 503);
        }
        $d = $result->data;
        $leads = $d['leads'] ?? [];
        $samples = $d['waveform']['samples'] ?? null;
        $leadIndex = array_search('II', $leads, true);
        $leadName = $leadIndex === false ? ($leads[0] ?? 'single lead') : 'II';
        $leadIndex = $leadIndex === false ? 0 : $leadIndex;

        $values = [];
        if (is_array($samples)) {
            foreach ($samples as $row) {
                $values[] = is_array($row) ? ($row[$leadIndex] ?? null) : $row;
            }
        }

        return response()->json([
            'ok' => true,
            'recording_id' => $d['recording_id'],
            'measured_at' => $d['measured_at'],
            'sampling_frequency_hz' => $d['sampling_frequency_hz'],
            'units' => $d['units'] ?? 'mV',
            'lead' => $leadName,
            'values' => $values,
            'available' => $values !== [],
            'signal_quality' => $d['signal_quality'],
            'data_origin' => $d['data_origin'],
            'delivery_mode' => $d['delivery_mode'],
            'source_ref' => $d['source_ref'],
            'prediction_id' => $d['prediction_id'],
        ]);
    }

    public function overview(): JsonResponse
    {
        $summary = $this->api->get('/dashboard/summary');

        return response()->json(['ok' => $summary->ok, 'totals' => $summary->data['totals'] ?? null, 'error' => $summary->error]);
    }
}
