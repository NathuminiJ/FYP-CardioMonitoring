<?php

namespace Tests;

use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use Illuminate\Support\Facades\Http;

abstract class TestCase extends BaseTestCase
{
    protected function setUp(): void
    {
        parent::setUp();

        // Tests must never call the real backend API or any external service.
        Http::preventStrayRequests();

        // Feature tests do not depend on the compiled front-end bundle.
        $this->withoutVite();
    }
}
