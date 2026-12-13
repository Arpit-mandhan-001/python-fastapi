from app.providers.mock_base import SeededMockProvider


class MockSMSProvider(SeededMockProvider):
    def __init__(self, **kwargs) -> None:
        super().__init__("sms", **kwargs)
