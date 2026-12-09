def png_size(blob: bytes) -> tuple[int, int]:
    return int.from_bytes(blob[16:20], "big"), int.from_bytes(blob[20:24], "big")
