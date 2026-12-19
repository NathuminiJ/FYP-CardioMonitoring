"""Phase 7 wearable simulator (software-only, research demo).

Publishes contract-compatible MQTT messages to the local Mosquitto broker.
All physiological vitals are synthetic (data_origin=simulated). ECG replay uses
real PTB-XL waveforms loaded via the project's frozen loader
(data_origin=public_dataset). The simulator never inserts records directly into
the backend database.
"""
