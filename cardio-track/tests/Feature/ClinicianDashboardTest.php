<?php

namespace Tests\Feature;

use GuzzleHttp\Promise\PromiseInterface;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\Http;
use Tests\TestCase;

/**
 * Dashboard ↔ backend contract tests. The Flask API is faked at the HTTP boundary with the
 * real response envelope; values are structural fixtures, not physiological data.
 */
class ClinicianDashboardTest extends TestCase
{
    private const PATIENT = '2c42fea2-bd03-4393-b129-9bb5476cc722';

    private function api(string $path): string
    {
        return config('cardiomon.api_base_url').$path;
    }

    /** @param array<string, mixed>|null $data */
    private function ok(?array $data, int $status = 200): PromiseInterface
    {
        return Http::response(['success' => true, 'data' => $data, 'error' => null, 'meta' => ['request_id' => 'req-test']], $status);
    }

    private function apiError(int $status, string $code, string $message): PromiseInterface
    {
        return Http::response(['success' => false, 'data' => null, 'error' => ['code' => $code, 'message' => $message], 'meta' => []], $status);
    }

    /** @return array<string, mixed> */
    private function signedIn(string $access = 'access-1', string $refresh = 'refresh-1'): array
    {
        return ['cardiomon' => [
            'access_token' => $access,
            'refresh_token' => $refresh,
            'user' => ['user_id' => 'u1', 'role' => 'clinician', 'display_name' => 'Dr. Test', 'email' => 'clinician@example.test'],
        ]];
    }

    public function test_protected_routes_redirect_to_login(): void
    {
        $this->get('/')->assertRedirect('/login');
        $this->get('/patients')->assertRedirect('/login');
        $this->getJson('/live/patients/'.self::PATIENT)->assertStatus(401);
    }

    public function test_clinician_login_stores_tokens_server_side(): void
    {
        Http::fake([$this->api('/auth/login') => $this->ok([
            'access_token' => 'access-1', 'refresh_token' => 'refresh-1',
            'user' => ['role' => 'clinician', 'display_name' => 'Dr. Test'],
        ])]);

        $this->post('/login', ['email' => 'clinician@example.test', 'password' => 'secret-pass'])
            ->assertRedirect('/')
            ->assertSessionHas('cardiomon.access_token', 'access-1');
    }

    public function test_invalid_credentials_are_rejected(): void
    {
        Http::fake([$this->api('/auth/login') => $this->apiError(401, 'INVALID_CREDENTIALS', 'Invalid email or password.')]);

        $this->from('/login')->post('/login', ['email' => 'clinician@example.test', 'password' => 'wrong-pass'])
            ->assertRedirect('/login')
            ->assertSessionHasErrors()
            ->assertSessionMissing('cardiomon');
    }

    public function test_patient_accounts_cannot_use_cardio_track(): void
    {
        Http::fake([
            $this->api('/auth/login') => $this->ok(['access_token' => 'p-access', 'refresh_token' => 'p-refresh', 'user' => ['role' => 'patient']]),
            $this->api('/auth/logout') => $this->ok(['revoked' => true]),
        ]);

        $this->from('/login')->post('/login', ['email' => 'patient@example.test', 'password' => 'secret-pass'])
            ->assertRedirect('/login')
            ->assertSessionMissing('cardiomon');
    }

    public function test_concurrent_expired_requests_share_one_token_refresh(): void
    {
        $refreshCalls = 0;
        Http::fake(function (Request $request) use (&$refreshCalls) {
            if (str_ends_with($request->url(), '/auth/refresh')) {
                $refreshCalls++;

                return $request->header('Authorization')[0] === 'Bearer refresh-1'
                    ? $this->ok(['access_token' => 'access-2', 'refresh_token' => 'refresh-2'])
                    : $this->apiError(401, 'TOKEN_REVOKED', 'Token has been revoked.');
            }

            return $request->header('Authorization')[0] === 'Bearer access-2'
                ? $this->ok(['patient' => ['patient_id' => self::PATIENT], 'device' => null, 'latest_reading' => null])
                : $this->apiError(401, 'TOKEN_EXPIRED', 'Token has expired.');
        });

        // Two polls carrying the same stale pair (as two in-flight browser requests would).
        $this->withSession($this->signedIn())->getJson('/live/patients/'.self::PATIENT)->assertOk();
        $this->withSession($this->signedIn())->getJson('/live/patients/'.self::PATIENT)->assertOk();

        $this->assertSame(1, $refreshCalls, 'The rotated refresh token must not be reused.');
    }

    public function test_patient_page_handles_missing_readings_and_no_model_result(): void
    {
        $empty = $this->ok(['items' => [], 'pagination' => ['page' => 1, 'per_page' => 50, 'total' => 0]]);
        Http::fake([
            $this->api('/patients/'.self::PATIENT.'/monitoring') => $this->ok([
                'patient' => ['patient_id' => self::PATIENT],
                'device' => ['device_id' => null],
                'latest_reading' => null,
                'latest_model_result' => ['prediction_id' => null, 'score' => null],
                'active_alerts' => [],
                'notification_count' => 0,
            ]),
            $this->api('/patients/'.self::PATIENT) => $this->ok([
                'patient_id' => self::PATIENT, 'display_code' => 'CMP-TEST', 'given_name' => 'Test', 'family_name' => 'Patient', 'status' => 'active',
            ]),
            $this->api('/*') => $empty,
        ]);

        $this->withSession($this->signedIn())->get('/patients/'.self::PATIENT)
            ->assertOk()
            ->assertSeeText('Test Patient')
            ->assertSeeText('Experimental AI classification')
            ->assertDontSeeText('Above threshold');
    }

    public function test_alert_resolution_requires_notes(): void
    {
        Http::fake();

        $this->withSession($this->signedIn())->from('/alerts')
            ->post('/alerts/a1/resolve', ['notes' => ''])
            ->assertSessionHasErrors('notes');
        Http::assertNothingSent();
    }

    public function test_alert_resolution_forwards_notes_to_backend(): void
    {
        Http::fake([$this->api('/alerts/a1/resolve') => $this->ok(['alert_id' => 'a1', 'status' => 'resolved'])]);

        $this->withSession($this->signedIn())->from('/alerts?alert=a1')
            ->post('/alerts/a1/resolve', ['notes' => 'Reviewed during demonstration.'])
            ->assertRedirect('/alerts?alert=a1')
            ->assertSessionHas('status');
        Http::assertSent(fn (Request $r) => str_ends_with($r->url(), '/alerts/a1/resolve')
            && $r['notes'] === 'Reviewed during demonstration.'
            && $r->header('Authorization')[0] === 'Bearer access-1');
    }

    public function test_lime_rows_show_discretised_condition_instead_of_unavailable_value(): void
    {
        $html = view('patients._explanation', ['explanation' => [
            'method' => 'LIME',
            'status' => 'completed',
            'payload' => ['top_features' => [[
                'feature_name' => 'sl__q_dur_ms',
                'unit' => 'ms',
                'feature_condition' => 'sl__q_dur_ms <= 0.00',
                'contribution' => 0.13,
                'direction' => 'increased_mi_score',
                'rank' => 1,
            ]]],
        ]])->render();

        $this->assertStringContainsString('sl__q_dur_ms &lt;= 0.00', $html);
        $this->assertStringNotContainsString('Unavailable ms', $html);
    }

    /** Fakes two patients: one with a high-priority open alert, one with no alerts but no readings. */
    private function fakeTwoPatients(): void
    {
        $quiet = '11111111-1111-1111-1111-111111111111';
        $urgent = '22222222-2222-2222-2222-222222222222';
        $page = fn (array $items) => $this->ok(['items' => $items, 'pagination' => ['page' => 1, 'per_page' => 100, 'total' => count($items)]]);
        Http::fake([
            $this->api('/patients/'.$quiet.'/monitoring') => $this->ok([
                'device' => ['device_id' => null], 'latest_reading' => null, 'latest_model_result' => ['prediction_id' => null], 'active_alerts' => [],
            ]),
            $this->api('/patients/'.$urgent.'/monitoring') => $this->ok([
                'device' => ['device_id' => null], 'latest_reading' => null, 'latest_model_result' => ['prediction_id' => null],
                'active_alerts' => [['alert_id' => 'a1', 'title' => 'Experimental elevated ECG classification score', 'priority' => 'high', 'status' => 'open', 'reason' => 'r', 'category' => 'ecg', 'created_at' => '2026-12-20T08:00:00+00:00']],
            ]),
            $this->api('/patients*') => $page([
                ['patient_id' => $quiet, 'display_code' => 'CMP-Q', 'given_name' => 'Quiet', 'family_name' => 'Patient', 'sex' => 'female', 'monitoring_status' => 'active', 'data_source' => 'synthetic_demo'],
                ['patient_id' => $urgent, 'display_code' => 'CMP-U', 'given_name' => 'Urgent', 'family_name' => 'Patient', 'sex' => 'male', 'monitoring_status' => 'active', 'data_source' => 'synthetic_demo'],
            ]),
            $this->api('/dashboard/summary') => $this->ok(['totals' => []]),
            $this->api('/*') => $page([]),
        ]);
    }

    public function test_overview_review_queue_lists_high_priority_patients_first(): void
    {
        $this->fakeTwoPatients();

        $this->withSession($this->signedIn())->get('/')
            ->assertOk()
            ->assertSeeInOrder(['data-testid="review-queue"', 'High priority', 'Urgent Patient', 'Monitoring issue', 'Quiet Patient'], false)
            ->assertSeeText('No readings received');
    }

    public function test_patient_list_review_filter_hides_patients_without_review_items(): void
    {
        $this->fakeTwoPatients();

        $this->withSession($this->signedIn())->get('/patients?review=needs_review')
            ->assertOk()
            ->assertSeeText('Urgent Patient')
            ->assertSeeText('Quiet Patient'); // no readings + no wearable is still a monitoring issue

        $this->withSession($this->signedIn())->get('/patients')
            ->assertOk()
            ->assertSeeInOrder(['Quiet Patient', 'Urgent Patient']); // list keeps backend order
    }
}
