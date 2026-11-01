class GatewayError(Exception):
    def __init__(self, code, status=400, retryable=False):
        self.code, self.status, self.retryable = code, status, retryable
        super().__init__(code)
