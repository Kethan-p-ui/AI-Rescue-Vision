"""Thread-safe pub/sub that pushes backend events to WebSocket clients."""
import asyncio


class EventBus:
    def __init__(self):
        self.loop = None
        self.clients = set()

    def subscribe(self):
        q = asyncio.Queue(maxsize=100)
        self.clients.add(q)
        return q

    def unsubscribe(self, q):
        self.clients.discard(q)

    def publish(self, message: dict):
        """Callable from any thread."""
        if not self.loop:
            return
        for q in list(self.clients):
            try:
                self.loop.call_soon_threadsafe(self._put, q, message)
            except RuntimeError:  # loop closed
                pass

    @staticmethod
    def _put(q, message):
        if not q.full():
            q.put_nowait(message)
