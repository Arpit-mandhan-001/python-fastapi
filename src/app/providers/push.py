from app.providers.mock_base import SeededMockProvider


class MockPushProvider(SeededMockProvider):
    def __init__(self, **kwargs) -> None:
        super().__init__("push", **kwargs)
