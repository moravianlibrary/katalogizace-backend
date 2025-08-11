from celery import Celery

celery_app = Celery("katalogizace-celery", broker="redis://127.0.0.1:6379")


@celery_app.task
def add(x, y):
    return x + y
