class Commands:
    def preview(self, value):
        return f"Preview: {value}"


def render(operation, value):
    if operation not in {"preview"}:
        raise ValueError(operation)
    return getattr(Commands(), operation)(value)
