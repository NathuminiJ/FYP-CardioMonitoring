<?php

namespace App\Http\Middleware;

use App\Services\CardioMonSession;
use Closure;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Response;

class EnsureClinicianSession
{
    public function __construct(private readonly CardioMonSession $cardiomon) {}

    public function handle(Request $request, Closure $next): Response
    {
        if (! $this->cardiomon->check()) {
            if ($request->expectsJson()) {
                return response()->json(['message' => 'Session expired. Please sign in again.'], 401);
            }

            return redirect()->guest(route('login'));
        }
        view()->share('currentUser', $this->cardiomon->user());

        return $next($request);
    }
}
