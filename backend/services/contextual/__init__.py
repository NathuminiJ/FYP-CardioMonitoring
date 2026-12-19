"""Phase 8 experimental contextual monitoring engine.

This package keeps contextual monitoring decisions separate from the frozen ECG
model: the model produces an MI-proxy classification score; this package only
combines that result with explicitly labelled device/telemetry context to create
transparent research monitoring events.
"""
