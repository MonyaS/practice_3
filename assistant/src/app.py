from __future__ import annotations

import logging

from flask import Flask
from flask_cors import CORS

import config
from apps.assistants.urls import assistant_blueprint
from apps.messages.urls import messages_blueprint
from apps.prompts.urls import prompts_blueprint
from apps.runs.urls import runs_blueprint
from apps.threads.urls import threads_blueprint

log = logging.getLogger(__name__)

DEV_ENVS = ("local", "dev")

logging.basicConfig(
    level=logging.DEBUG if config.DEBUG else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def create_app() -> Flask:
    flask_app = Flask(__name__)
    CORS(flask_app)
    for blueprint in (
        assistant_blueprint,
        messages_blueprint,
        runs_blueprint,
        threads_blueprint,
        prompts_blueprint,
    ):
        flask_app.register_blueprint(blueprint)

    @flask_app.get("/health")
    def health():
        return {"status": "ok"}, 200

    return flask_app


app = create_app()


def warn_about_config() -> None:
    if not config.ENV:
        log.warning("ENV is not set: running the production server (waitress)")
    if not config.AUTHORIZATION_TOKEN:
        log.warning(
            "AUTHORIZATION_TOKEN is empty: every protected endpoint will answer 401"
        )


if __name__ == "__main__":
    warn_about_config()
    if config.ENV in DEV_ENVS:
        app.run(host="127.0.0.1", port=config.PORT, debug=config.DEBUG)
    else:
        from waitress import serve

        serve(app, host="0.0.0.0", port=config.PORT)
