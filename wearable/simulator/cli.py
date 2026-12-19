from __future__ import annotations

import argparse

from .config import SimulatorConfig
from .publisher import Simulator
from .scenarios import SCENARIO_DESCRIPTIONS


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m wearable.simulator",
        description=(
            "CardioMon Phase 7 wearable simulator. Publishes contract-compatible MQTT messages. "
            "Vitals are synthetic (data_origin=simulated). ECG replay uses real PTB-XL records "
            "(data_origin=public_dataset)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-scenarios", help="List available software demonstration scenarios")

    run = sub.add_parser("run", help="Run a scenario against the MQTT broker")
    run.add_argument("--config", help="JSON config file (see config.example.json)")
    run.add_argument("--scenario", default="A", choices=sorted(SCENARIO_DESCRIPTIONS))
    run.add_argument("--device", default="cm-sim-000001")
    run.add_argument("--boot-id", type=int, default=1)
    run.add_argument("--interval", type=float, default=2.0)
    run.add_argument("--iterations", type=int)
    run.add_argument("--duration", type=float)
    run.add_argument("--ecg-id", type=int, default=3)
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--broker-host")
    run.add_argument("--broker-port", type=int)
    run.add_argument("--evidence-out")
    run.add_argument("--buffer-path", default=".tmp/simulator_buffer.jsonl")
    run.add_argument("--replay-buffer", action="store_true")
    run.add_argument("--once", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "list-scenarios":
        for key, desc in SCENARIO_DESCRIPTIONS.items():
            print(f"{key}: {desc}")
        return 0

    cfg = SimulatorConfig.from_args(args)
    print("[sim] CardioMon wearable simulator")
    print(
        f"[sim] scenario={cfg.scenario} device={cfg.device_id} boot_id={cfg.boot_id} "
        f"ecg_id={cfg.ecg_id} seed={cfg.seed}"
    )
    print(
        f"[sim] broker={cfg.broker_host}:{cfg.broker_port} interval={cfg.interval_s}s "
        f"iterations={cfg.iterations or 'scenario-length'}"
    )
    print("[sim] NOTE: vitals are synthetic (data_origin=simulated). ECG is real PTB-XL replay.")
    print("[sim] NOTE: AI inference is performed by backend API; this simulator does not fake model scores.")
    sim = Simulator(cfg)
    if cfg.replay_buffer:
        sim.connect()
        sim.replay_buffer()
        sim.close()
        return 0
    result = sim.run()
    print(
        f"[sim] complete published={result['published']} ecg_published={result['ecg_published']} "
        f"buffer_remaining={result['buffer_remaining']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
