<?php

namespace App\Services;

use App\Exceptions\BackendSessionExpired;
use Illuminate\Contracts\Cache\LockTimeoutException;
use Illuminate\Contracts\Session\Session;
use Illuminate\Support\Facades\Cache;

/**
 * Authenticated backend access for the signed-in clinician.
 *
 * The JWT pair lives only in the server-side Laravel session. An expired access token is
 * refreshed once (the backend rotates the refresh token); if that fails the session is
 * cleared and BackendSessionExpired is raised so the user is sent back to the login page.
 */
class CardioMonSession
{
    private const KEY = 'cardiomon';

    public function __construct(
        private readonly BackendApiClient $client,
        private readonly Session $session,
    ) {}

    public function login(string $email, string $password): ApiResult
    {
        $result = $this->client->call('POST', '/auth/login', ['email' => $email, 'password' => $password]);
        if (! $result->ok) {
            return $result;
        }
        $role = $result->data['user']['role'] ?? null;
        if (! in_array($role, ['clinician', 'admin'], true)) {
            $this->client->call('POST', '/auth/logout', [], $result->data['access_token'] ?? null);

            return new ApiResult(false, 403, null, 'Cardio Track is for clinicians and administrators. Patients should use the Heart Guard app.', 'FORBIDDEN');
        }
        $this->session->regenerate();
        $this->session->put(self::KEY, [
            'access_token' => $result->data['access_token'],
            'refresh_token' => $result->data['refresh_token'],
            'user' => $result->data['user'],
        ]);

        return $result;
    }

    public function logout(): void
    {
        $state = $this->session->get(self::KEY);
        if (is_array($state)) {
            $this->client->call('POST', '/auth/logout', [], $state['access_token'] ?? null);
            $this->client->call('POST', '/auth/logout', [], $state['refresh_token'] ?? null);
        }
        $this->session->forget(self::KEY);
        $this->session->invalidate();
        $this->session->regenerateToken();
    }

    public function check(): bool
    {
        return is_array($this->session->get(self::KEY)) && ! empty($this->session->get(self::KEY)['access_token']);
    }

    /** @return array<string, mixed>|null */
    public function user(): ?array
    {
        return $this->session->get(self::KEY)['user'] ?? null;
    }

    /** @param array<string, mixed> $query */
    public function get(string $path, array $query = []): ApiResult
    {
        return $this->request('GET', $path, $query);
    }

    /** @param array<string, mixed> $payload */
    public function post(string $path, array $payload = [], ?float $timeout = null): ApiResult
    {
        return $this->request('POST', $path, $payload, $timeout);
    }

    /** @param array<string, mixed> $payload */
    public function patch(string $path, array $payload = []): ApiResult
    {
        return $this->request('PATCH', $path, $payload);
    }

    /** @param array<string, mixed> $payload */
    private function request(string $method, string $path, array $payload, ?float $timeout = null): ApiResult
    {
        $state = $this->session->get(self::KEY);
        if (! is_array($state)) {
            throw new BackendSessionExpired('Not signed in.');
        }
        $result = $this->client->call($method, $path, $payload, $state['access_token'], $timeout);
        if ($result->status !== 401) {
            return $result;
        }
        $pair = $this->refreshPair((string) ($state['refresh_token'] ?? ''), (string) $state['access_token']);
        if ($pair === null) {
            $this->session->forget(self::KEY);
            throw new BackendSessionExpired('Your session has expired. Please sign in again.');
        }
        $state['access_token'] = $pair['access_token'];
        $state['refresh_token'] = $pair['refresh_token'];
        $this->session->put(self::KEY, $state);

        return $this->client->call($method, $path, $payload, $state['access_token'], $timeout);
    }

    /**
     * The backend rotates (revokes) the refresh token on use. Concurrent dashboard polls can hit an
     * expired access token together, and Laravel writes the whole session back at the end of each
     * request, so a request may carry an already-rotated pair. Each rotation is therefore recorded
     * as old-refresh-hash -> new pair (server-side cache, never sent to the browser) and resolved
     * under a lock, so only one real refresh happens and stale copies follow the chain.
     *
     * @return array{access_token: string, refresh_token: string}|null
     */
    private function refreshPair(string $refreshToken, string $failedAccessToken): ?array
    {
        if ($refreshToken === '') {
            return null;
        }
        $key = fn (string $t) => 'cardiomon-refresh:'.hash('sha256', $t);
        try {
            return Cache::lock('cardiomon-refresh-lock:'.hash('sha256', $this->session->getId()), 10)
                ->block(8, function () use ($key, $refreshToken, $failedAccessToken) {
                    $latest = $refreshToken;
                    $pair = null;
                    for ($hops = 0; $hops < 50 && is_array($next = Cache::get($key($latest))); $hops++) {
                        $pair = $next;
                        $latest = $next['refresh_token'];
                    }
                    if ($pair !== null && $pair['access_token'] !== $failedAccessToken) {
                        return $pair;
                    }
                    $refreshed = $this->client->call('POST', '/auth/refresh', [], $latest);
                    if (! $refreshed->ok) {
                        return null;
                    }
                    $new = [
                        'access_token' => $refreshed->data['access_token'],
                        'refresh_token' => $refreshed->data['refresh_token'],
                    ];
                    Cache::put($key($latest), $new, now()->addHours(12));

                    return $new;
                });
        } catch (LockTimeoutException) {
            return null;
        }
    }
}
