<?php

namespace App\Providers;

use App\Services\BackendApiClient;
use Illuminate\Support\ServiceProvider;

class AppServiceProvider extends ServiceProvider
{
    /**
     * Register any application services.
     */
    public function register(): void
    {
        $this->app->singleton(BackendApiClient::class, fn () => new BackendApiClient(
            (string) config('cardiomon.api_base_url'),
            (float) config('cardiomon.api_timeout_seconds'),
        ));
    }

    /**
     * Bootstrap any application services.
     */
    public function boot(): void
    {
        //
    }
}
