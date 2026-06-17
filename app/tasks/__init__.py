"""Celery task modules for DOMIQ application.

Provides a small `LazyTask` helper so task modules can expose task
objects without requiring the Celery instance to be initialized at
import time. This is necessary on platforms (Windows) where worker
processes use the spawn start method and module import order can cause
`app.extensions.celery` to be `None` when task modules are imported.

This module includes lightweight debug logging to help diagnose
task-construction timing issues when workers spawn child processes.
"""

import structlog

logger = structlog.get_logger(__name__)


class LazyTask:
	"""Proxy for a Celery task that is created on first use.

	The `factory` callable should return the actual Celery task when
	invoked. The proxy will call the factory once and delegate all
	attribute access and calls to the real task.
	"""

	def __init__(self, factory):
		self._factory = factory
		self._task = None

	def _ensure_task(self):
		if self._task is None:
			logger.debug("LazyTask: building task via factory", factory=repr(self._factory))
			self._task = self._factory()
			if self._task is None:
				logger.error("LazyTask: factory returned None - Celery may not be initialized yet")
				raise RuntimeError("Celery task factory did not return a task; Celery may not be initialized")
		logger.debug("LazyTask: returning built task", task=getattr(self._task, 'name', repr(self._task)))
		return self._task

	def __call__(self, *args, **kwargs):
		return self._ensure_task()(*args, **kwargs)

	def __getattr__(self, name):
		return getattr(self._ensure_task(), name)


def lazy_tasks_from_builder(builder, count):
	"""Return a tuple of `count` LazyTask proxies for a builder that returns multiple tasks.

	Example: `(a, b) = lazy_tasks_from_builder(_build_tasks, 2)`
	"""
	# If the Celery instance is already initialized, build tasks now so
	# they are registered with the worker on import. Otherwise return
	# LazyTask proxies which will construct the real tasks later.
	try:
		from app import extensions as _ext
		_celery = getattr(_ext, "celery", None)
		logger.debug("lazy_tasks_from_builder: detected celery instance?", has_celery=bool(_celery))
		# If the extensions module does not yet have a Celery instance (common
		# in worker child processes on Windows spawn), try to use Celery's
		# current_app which is set during worker initialization.
		if not _celery:
			try:
				from celery import current_app as _current
				_curr = _current._get_current_object()
				if _curr is not None:
					_celery = _curr
					try:
						_ext.celery = _curr
					except Exception:
						pass
				logger.debug("lazy_tasks_from_builder: fell back to celery.current_app", has_celery=bool(_celery))
			except Exception as exc:
				logger.debug("lazy_tasks_from_builder: celery.current_app unavailable", error=str(exc))
	except Exception as exc:
		logger.exception("lazy_tasks_from_builder: failed to inspect app.extensions", error=str(exc))
		_celery = None

	if _celery:
		logger.debug("lazy_tasks_from_builder: building tasks eagerly")
		_tasks = builder()
		if not isinstance(_tasks, (list, tuple)):
			raise RuntimeError("Task builder must return a sequence of tasks")
		return tuple(_tasks[i] for i in range(min(count, len(_tasks))))

	return tuple(LazyTask(lambda i=i: builder()[i]) for i in range(count))

