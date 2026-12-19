<?php

namespace App\Http\Controllers;

use App\Services\CardioMonSession;
use Illuminate\Contracts\View\View;
use Illuminate\Http\RedirectResponse;
use Illuminate\Http\Request;

class AuthController extends Controller
{
    public function __construct(private readonly CardioMonSession $cardiomon) {}

    public function show(): View|RedirectResponse
    {
        return $this->cardiomon->check() ? redirect()->route('overview') : view('auth.login');
    }

    public function login(Request $request): RedirectResponse
    {
        $credentials = $request->validate([
            'email' => ['required', 'email', 'max:254'],
            'password' => ['required', 'string', 'max:256'],
        ]);
        $result = $this->cardiomon->login($credentials['email'], $credentials['password']);
        if (! $result->ok) {
            $message = match (true) {
                $result->unreachableBackend() => $result->error,
                $result->status === 401, $result->status === 422 => 'Invalid email or password.',
                default => $result->error ?? 'Sign-in failed.',
            };

            return back()->withInput($request->only('email'))->withErrors(['email' => $message]);
        }

        return redirect()->intended(route('overview'));
    }

    public function logout(): RedirectResponse
    {
        $this->cardiomon->logout();

        return redirect()->route('login')->with('status', 'You have been signed out.');
    }
}
