<?php

use App\Http\Controllers\AlertController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\DeviceController;
use App\Http\Controllers\LiveDataController;
use App\Http\Controllers\OverviewController;
use App\Http\Controllers\PatientController;
use App\Http\Controllers\PredictionController;
use App\Http\Controllers\ResearchController;
use App\Http\Controllers\SystemStatusController;
use Illuminate\Support\Facades\Route;

Route::get('/login', [AuthController::class, 'show'])->name('login');
Route::post('/login', [AuthController::class, 'login'])->middleware('throttle:10,1')->name('login.attempt');
Route::post('/logout', [AuthController::class, 'logout'])->name('logout');
Route::get('/system-status', SystemStatusController::class)->name('system.status');

Route::middleware('clinician')->group(function () {
    Route::get('/', OverviewController::class)->name('overview');

    Route::get('/patients', [PatientController::class, 'index'])->name('patients.index');
    Route::get('/patients/create', [PatientController::class, 'create'])->name('patients.create');
    Route::post('/patients', [PatientController::class, 'store'])->name('patients.store');
    Route::get('/patients/{patient}', [PatientController::class, 'show'])->name('patients.show');
    Route::get('/patients/{patient}/edit', [PatientController::class, 'edit'])->name('patients.edit');
    Route::put('/patients/{patient}', [PatientController::class, 'update'])->name('patients.update');
    Route::post('/patients/{patient}/device', [PatientController::class, 'assignDevice'])->name('patients.device');

    Route::post('/patients/{patient}/analyse', [PredictionController::class, 'analyse'])->name('predictions.analyse');
    Route::post('/predictions/{prediction}/lime', [PredictionController::class, 'lime'])->name('predictions.lime');
    Route::get('/explainability', [PredictionController::class, 'index'])->name('explainability');

    Route::get('/alerts', [AlertController::class, 'index'])->name('alerts.index');
    Route::post('/alerts/{alert}/acknowledge', [AlertController::class, 'acknowledge'])->name('alerts.acknowledge');
    Route::post('/alerts/{alert}/resolve', [AlertController::class, 'resolve'])->name('alerts.resolve');

    Route::get('/devices', [DeviceController::class, 'index'])->name('devices.index');
    Route::post('/devices', [DeviceController::class, 'store'])->name('devices.store');

    Route::get('/research', [ResearchController::class, 'index'])->name('research');
    Route::get('/research/figures/{phase}/{file}', [ResearchController::class, 'figure'])
        ->where(['phase' => 'phase4|phase5', 'file' => '[A-Za-z0-9_\-]+\.png'])->name('research.figure');

    Route::prefix('live')->name('live.')->group(function () {
        Route::get('/patients/{patient}', [LiveDataController::class, 'patient'])->name('patient');
        Route::get('/ecg/{recording}', [LiveDataController::class, 'ecg'])->name('ecg');
        Route::get('/overview', [LiveDataController::class, 'overview'])->name('overview');
    });
});
