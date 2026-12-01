def label_for(value):
    if value is None:
        return "(none)"
    stripped = value.strip()
    if not stripped:
        return "(blank)"
    return stripped
