from django.apps import AppConfig


class NotesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.notes'

    def ready(self):
        from celery.signals import worker_ready

        worker_ready.connect(self._warmup_embeddings)

    @staticmethod
    def _warmup_embeddings(**_kwargs):
        """Прогрев модели эмбеддингов при старте воркера"""
        import logging

        logger = logging.getLogger(__name__)
        try:
            from .embeddings import get_embedding

            get_embedding('warmup')
            logger.info('Embedding model warmed up')
        except Exception as exc:
            logger.warning('Embedding warmup skipped: %s', exc)
