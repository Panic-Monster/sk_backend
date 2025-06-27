from concurrent.futures import ThreadPoolExecutor

from flask import Flask

class ThreadPool:
    def __init__(self, app:Flask):
        self.executor = None
        self.app = app
        if app:
            self.init_app()

    def init_app(self):
        if self.app.config.get('THREAD_POOL_SIZE'):
            self.executor = ThreadPoolExecutor(max_workers=self.app.config.get('THREAD_POOL_SIZE'))

    def submit(self, func, *args):
        if not self.executor:
            raise Exception("Thread pool is not initialized")
        return self.executor.submit(func, *args)