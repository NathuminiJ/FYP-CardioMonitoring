# MQTT infrastructure (Eclipse Mosquitto)

| File | Purpose | Status |
|---|---|---|
| `mosquitto.dev.conf` | Local development broker on `127.0.0.1:1883`. Anonymous access is limited to processes on this Mac | **In use** (Phase 1) |
| `mosquitto.device.conf.example` | Authenticated broker for the ESP32: per-device credentials, ACL, TLS listener on the LAN | Template (Phase 3). Syntax validated with throwaway credentials |
| `acl.example` | Deny-by-default ACL: each device may use only its own topics | Template (Phase 3) |
| `data/` | Broker persistence database (git-ignored) | Runtime |
| `secrets/` | Password file, CA and broker key material (git-ignored; never commit) | Created in Phase 3 |

Topic structure, QoS and payload rules: [`documentation/architecture/mqtt-topic-conventions.md`](../../documentation/architecture/mqtt-topic-conventions.md).

## Local development broker (Phase 1)

```bash
scripts/start_mqtt.sh --background      # start (validates the config first)
scripts/status.sh                       # check all services
.venv/bin/python scripts/mqtt_pubsub_test.py --count 20 --qos 1   # round-trip test
scripts/stop_all.sh                     # stop everything started by the scripts
```

The broker runs from the project root because the config uses project-relative paths. Logs are written to `logs/mqtt.log`.

> Do not start the Homebrew service (`brew services start mosquitto`) at the same time. It would also try to use port 1883. `scripts/start_mqtt.sh` reports which process owns the port if it is already taken.

**Security boundary:** the only listener is bound to `127.0.0.1`, so devices on the Wi-Fi network cannot connect. This was verified in Phase 1: a TCP connection to the Mac's LAN address on port 1883 was refused. Never change the bind address to `0.0.0.0` in this file.

## Future authenticated configuration for the ESP32 (Phase 3)

The ESP32 cannot reach a loopback-only broker. When physical-device integration starts, use the template below instead of opening the development broker.

1. **Create the secrets directory** (git-ignored, owner-only permissions):
   ```bash
   mkdir -p infrastructure/mqtt/secrets && chmod 700 infrastructure/mqtt/secrets
   ```
2. **Create credentials**, one user for the backend and one per device (username = `device_id`). You will be prompted for each password; use long random values, for example from `openssl rand -base64 24`:
   ```bash
   mosquitto_passwd -c infrastructure/mqtt/secrets/passwords cardiomon-backend
   mosquitto_passwd    infrastructure/mqtt/secrets/passwords cm-esp32-a1b2c3
   chmod 600 infrastructure/mqtt/secrets/passwords
   ```
   Mosquitto 2.1 warns if these files are readable by others or do not belong to the user's group. Future versions will refuse to load them.
3. **Create a development CA and broker certificate.** The certificate must contain the Mac's LAN IP, because the ESP32 checks it:
   ```bash
   cd infrastructure/mqtt/secrets
   openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=CardioMonitoring Dev CA" -keyout ca.key -out ca.crt
   openssl req -newkey rsa:2048 -nodes -subj "/CN=<LAN_IP>" -keyout broker.key -out broker.csr
   printf "subjectAltName=IP:<LAN_IP>,IP:127.0.0.1\n" > san.ext
   openssl x509 -req -in broker.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -extfile san.ext -out broker.crt
   chmod 600 *.key
   ```
   Only `ca.crt` (public) is embedded in the ESP32 firmware. `ca.key` never leaves the Mac.
4. **Render the configuration:**
   ```bash
   cp infrastructure/mqtt/acl.example infrastructure/mqtt/acl.conf
   sed -e "s|<ABSOLUTE_PROJECT_PATH>|$PWD|g" -e "s|<LAN_IP_OF_THIS_MAC>|<LAN_IP>|g" \
       infrastructure/mqtt/mosquitto.device.conf.example > infrastructure/mqtt/mosquitto.device.conf
   mosquitto --test-config -c infrastructure/mqtt/mosquitto.device.conf
   ```
5. **Firmware settings** (stored in a git-ignored `secrets.h`, never in source control): Wi-Fi SSID and password, broker host = LAN IP, port 8883, username = `device_id`, its password, and the CA certificate. See `wearable/README.md`.
6. **Backend settings:** set `MQTT_USERNAME` / `MQTT_PASSWORD` in `.env` (see `.env.example`).

**Rules:**
* Use a trusted private network only.
* Never port-forward 1883 or 8883 on the router.
* Revoke a lost device with `mosquitto_passwd -D infrastructure/mqtt/secrets/passwords <device_id>` and restart the broker.

Phase 1 validation of the template: it was rendered in a temporary directory with a throwaway CA, broker certificate, passwords and ACL, and `mosquitto --test-config` reported "Configuration file is OK". The temporary material was deleted. This checks syntax only. Authenticated TLS connections from an ESP32 will be tested in Phase 3.
