class ProviderError(RuntimeError):
    """An error returned while retrieving data from a named provider."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
