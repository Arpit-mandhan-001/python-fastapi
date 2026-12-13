from app.providers.mock_base import SeededMockProvider


class MockEmailProvider(SeededMockProvider):
    def __init__(self, **kwargs) -> None:
        super().__init__("email", **kwargs)
