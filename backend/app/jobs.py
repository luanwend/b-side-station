from flask import current_app

from .avatar_storage import backend


def delete_avatar_job(filename):
    # RQ imports this function in a separate process, so it creates its own
    # application context from the same environment configuration.
    from . import create_app

    app = create_app()
    with app.app_context():
        backend().delete(filename)


def delete_avatar_later(filename):
    if not filename:
        return
    if current_app.config.get("JOB_QUEUE_MODE", "sync") == "rq":
        try:
            from redis import Redis
            from rq import Queue

            connection = Redis.from_url(current_app.config["REDIS_URL"])
            Queue("bside", connection=connection).enqueue(
                delete_avatar_job,
                filename,
                job_timeout=60,
                result_ttl=0,
            )
            return
        except Exception:
            current_app.logger.exception(
                "Could not enqueue avatar cleanup; deleting synchronously."
            )
    backend().delete(filename)
