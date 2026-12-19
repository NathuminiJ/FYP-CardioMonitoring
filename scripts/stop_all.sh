#!/usr/bin/env bash
# Stop services started by start_all.sh / start_*.sh --background (uses PID files in .run/).
#   scripts/stop_all.sh                 # stop everything (reverse start order)
#   scripts/stop_all.sh backend         # stop selected services only
# Services: heart_guard_web dashboard subscriber backend mqtt
source "$(dirname "$0")/lib/common.sh"

ALL_SERVICES=(heart_guard_web dashboard subscriber backend mqtt)
SERVICES=("$@")
[[ ${#SERVICES[@]} -gt 0 ]] || SERVICES=("${ALL_SERVICES[@]}")

for service in "${SERVICES[@]}"; do
  case " ${ALL_SERVICES[*]} " in
    *" $service "*) stop_service "$service" ;;
    *) die "Unknown service '$service'. Expected one of: ${ALL_SERVICES[*]}" ;;
  esac
done
