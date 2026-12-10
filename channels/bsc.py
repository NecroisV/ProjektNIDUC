import random


class Bsc:
    """Binary Symmetric Channel (BSC) — niezależne odwracanie bitów z prawdopodobieństwem p."""

    def __init__(self, error_chance: float, package_lose_chance: float = 0.0):
        if not 0.0 <= error_chance <= 1.0:
            raise ValueError("Prawdopodobieństwo błędu musi wynosić od 0 do 1")
        if not 0.0 <= package_lose_chance <= 1.0:
            raise ValueError("Prawdopodobieństwo utraty ramki musi wynosić od 0 do 1")

        self.error_chance = error_chance
        self.package_lose_chance = package_lose_chance

        # Statystyki kanału
        self.frames_sent = 0
        self.frames_lost = 0
        self.bits_flipped = 0

    def reset_stats(self):
        self.frames_sent = 0
        self.frames_lost = 0
        self.bits_flipped = 0

    def send_data(self, raw: bytes | None) -> bytes | None:
        if raw is None:
            return None

        self.frames_sent += 1

        if random.random() < self.package_lose_chance:
            self.frames_lost += 1
            return None

        corrupted = bytearray(raw)
        for i in range(len(corrupted)):
            for bit in range(8):
                if random.random() < self.error_chance:
                    corrupted[i] ^= 1 << bit
                    self.bits_flipped += 1

        return bytes(corrupted)
