class NamespaceNotRegisteredError(ValueError):
    """Raised when a requested namespace has no registered backend."""

    def __init__(self, namespace: str):
        self.namespace = namespace
        super().__init__(f"namespace '{namespace}' is not registered")

