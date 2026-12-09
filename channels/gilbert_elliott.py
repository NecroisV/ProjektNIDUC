import random


class GilbertElliottChannel:
    """
    Dwustanowy kanał Gilberta-Elliotta (GE):
    - Stan G ('GOOD'): niski błąd bitowy p_good, przejście do B z p_gb
    - Stan B ('BAD'): wysoki błąd bitowy p_bad, przejście do G z p_bg
    """

    def __init__(
        self,
        p_good: float,
        p_bad: float,
        p_gb: float,
        p_bg: float,
        initial_state: str = "GOOD",
        package_lose_chance: float = 0.0,
    ):
        for name, val in [
            ("p_good", p_good),
            ("p_bad", p_bad),
            ("p_gb", p_gb),
            ("p_bg", p_bg),
            ("package_lose_chance", package_lose_chance),
        ]:
            if not 0.0 <= val <= 1.0:
                raise ValueError(f"{name} musi wynosić od 0 do 1")

        if initial_state not in ("GOOD", "BAD"):
            raise ValueError("initial_state musi być równe 'GOOD' lub 'BAD'")

        self.p_good = p_good
        self.p_bad = p_bad
        self.p_gb = p_gb
        self.p_bg = p_bg
        self.state = initial_state
        self.initial_state = initial_state
        self.package_lose_chance = package_lose_chance

        # Statystyki kanału
        self.frames_sent = 0
        self.frames_lost = 0
        self.bits_flipped = 0
        self.good_bits = 0
        self.bad_bits = 0
        self.state_transitions = 0

    def reset_stats(self):
        self.state = self.initial_state
        self.frames_sent = 0
        self.frames_lost = 0
        self.bits_flipped = 0
        self.good_bits = 0
        self.bad_bits = 0
        self.state_transitions = 0

    @property
    def current_error_chance(self) -> float:
        return self.p_good if self.state == "GOOD" else self.p_bad

    def _step_state(self):
        if self.state == "GOOD":
            if random.random() < self.p_gb:
                self.state = "BAD"
                self.state_transitions += 1
        else:
            if random.random() < self.p_bg:
                self.state = "GOOD"
                self.state_transitions += 1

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
                self._step_state()

                if self.state == "GOOD":
                    self.good_bits += 1
                    err_prob = self.p_good
                else:
                    self.bad_bits += 1
                    err_prob = self.p_bad

                if random.random() < err_prob:
                    corrupted[i] ^= 1 << bit
                    self.bits_flipped += 1

        return bytes(corrupted)
