<?php

namespace App\Exceptions;

use RuntimeException;

/** Raised when the backend rejects both the access token and the refresh token. */
class BackendSessionExpired extends RuntimeException {}
