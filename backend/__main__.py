"""Development server: ``python -m backend`` (binds to BACKEND_HOST:BACKEND_PORT, default 127.0.0.1:5001).

Port 5001 is used because macOS reserves port 5000 for the AirPlay Receiver.
Both servers below are for local development only.
"""

from backend.app import create_app
from backend.devserver import serve


def main() -> None:
    app = create_app()
    host = app.config["BACKEND_HOST"]
    port = app.config["BACKEND_PORT"]
    app.logger.info("Starting %s environment on http://%s:%s", app.config["ENV_NAME"], host, port)
    if app.config["DEBUG"]:
        # The auto-reloader needs Werkzeug's run_simple, which keeps the slow reverse-DNS lookup at start-up.
        app.run(host=host, port=port, debug=True, use_reloader=True)
    else:
        serve(app, host, port)


if __name__ == "__main__":
    main()
