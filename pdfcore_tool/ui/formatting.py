def human_bytes(value) -> str:
    try:
        size = float(value or 0)
    except Exception:
        return "0 B"
    if size < 0:
        return f"-{human_bytes(abs(size))}"
    units = ["B", "KB", "MB", "GB", "TB"]
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} TB"

def pct(value) -> str:
    try:
        return f"{float(value or 0):.2f}%"
    except Exception:
        return "0.00%"
