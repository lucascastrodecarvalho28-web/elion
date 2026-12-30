"""Ciclo de vida das duas interfaces no mesmo loop do servidor."""

import asyncio
import logging
from contextlib import AsyncExitStack
from functools import partial
from time import monotonic

import uvicorn
from telegram.ext import Application

from elion.interfaces.api.auth_routes import error, log_request_event
from elion.interfaces.telegram import WorkRejected

logger = logging.getLogger(__name__)


class JointFailure(RuntimeError):
    """Diagnóstico sem a mensagem ou o objeto da exceção da biblioteca."""

    def __init__(self, stage, classification):
        self.stage = stage
        self.classification = classification
        super().__init__(f"ELION conjunto: falha em {stage} ({classification}).")


class WorkTracker:
    """Admissão e drenagem no loop único, inclusive após cancelamento do cliente."""

    def __init__(self):
        self.accepting = False
        self.pending = set()

    async def run(self, function, *args, **kwargs):
        if not self.accepting:
            raise WorkRejected
        loop = asyncio.get_running_loop()
        work = loop.run_in_executor(None, partial(function, *args, **kwargs))
        self.track(work)
        return await asyncio.shield(work)

    def track(self, work):
        self.pending.add(work)
        work.add_done_callback(self._finished)

    def _finished(self, work):
        self.pending.discard(work)
        if not work.cancelled():
            # Recupere também a exceção de trabalho cujo cliente já saiu.
            work.exception()

    async def drain(self):
        while self.pending:
            batch = tuple(self.pending)
            await asyncio.gather(*batch, return_exceptions=True)
            self.pending.difference_update(batch)


class AdmissionMiddleware:
    def __init__(self, app, tracker):
        self.app = app
        self.tracker = tracker

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if not self.tracker.accepting:
            started = monotonic()
            response = error(503)
            log_request_event(
                method=scope.get("method", ""),
                path=scope.get("path", ""),
                status=503,
                started=started,
                code="service_unavailable",
                outcome="error",
                response=response,
            )
            return await response(scope, receive, send)

        # A reserva da A.3.3 vive em scope["state"] e pode sobreviver à tarefa ASGI.
        done = asyncio.get_running_loop().create_future()
        self.tracker.track(done)
        try:
            await self.app(scope, receive, send)
        finally:
            work = scope.get("state", {}).get("work")
            if work is not None and work.running():
                self.tracker.track(asyncio.wrap_future(work))
            done.set_result(None)


class JointServer(uvicorn.Server):
    def __init__(self, config, application, tracker):
        super().__init__(config)
        self.application = application
        self.tracker = tracker
        self.stopping = False
        self.polling = False
        self.cleanup_failures = []
        self.cancelled_during_cleanup = False

    def handle_exit(self, sig, frame):
        # O processo precisa sair do shared_runtime antes de terminar por sinal.
        self.tracker.accepting = False
        self.should_exit = True

    async def main_loop(self):
        # O Uvicorn chama main_loop somente após vincular a porta.
        self.stage = "Telegram.start_polling"
        await self.application.updater.start_polling()
        self.polling = True
        if not self.should_exit:
            self.tracker.accepting = True
            self.stage = "Uvicorn.main_loop"
            await super().main_loop()

    async def cleanup(self, operation, callback):
        try:
            task = asyncio.create_task(callback())
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    self.cancelled_during_cleanup = True
            task.result()
        except (Exception, asyncio.CancelledError) as exc:
            self.cleanup_failures.append((operation, type(exc).__name__))
            logger.error("Falha no encerramento de %s (%s).", operation, type(exc).__name__)

    async def shutdown(self, sockets=None):
        if self.stopping:
            return
        self.stopping = True
        self.tracker.accepting = False
        updater = self.application.updater
        if self.polling or updater.running:
            await self.cleanup("polling", updater.stop)
        if self.started:
            await self.cleanup("HTTP", partial(super().shutdown, sockets=sockets))

    async def run_joint(self):
        self.stage = "Telegram.initialize"
        try:
            return await self._run_joint()
        except (Exception, SystemExit) as exc:
            failure = JointFailure(self.stage, type(exc).__name__)
        # Fora do except para não reter a exceção original em __context__.
        raise failure

    async def _run_joint(self):
        app = self.application
        async with AsyncExitStack() as stack:
            stack.push_async_callback(self.cleanup, "Telegram", app.shutdown)
            try:
                await app.initialize()
            except BaseException:
                # PTB 22.8: Application.shutdown é inerte antes do fim de initialize.
                # Bot.shutdown consulta o estado dos transportes mesmo se getMe falhou.
                if isinstance(app, Application):
                    if app.updater:
                        await self.cleanup("Updater", app.updater.shutdown)
                    await self.cleanup("processador", app.update_processor.shutdown)
                    await self.cleanup("Bot", app.bot.shutdown)
                raise
            self.stage = "Telegram.start"
            stack.push_async_callback(self.cleanup, "trabalhos", self.tracker.drain)
            try:
                await app.start()
            finally:
                if app.running:
                    stack.push_async_callback(self.cleanup, "processamento Telegram", app.stop)
            stack.push_async_callback(self.shutdown)
            self.stage = "Uvicorn.serve"
            await self.serve()
            if not self.started:
                raise RuntimeError("Servidor HTTP não iniciou.")
        if self.cleanup_failures:
            self.stage = "encerrar interfaces"
            raise RuntimeError("Falha ao encerrar as interfaces do ELION.")
        if self.cancelled_during_cleanup:
            raise asyncio.CancelledError
