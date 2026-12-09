import random


class GilbertElliott:
    def __init__(self, error_good, error_bad, p, r):

        for value in (error_good, error_bad, p, r):
            if not 0 <= value <= 1:
                raise ValueError("Niepoprawne prawdopodobieństwo")

        self.error_good = error_good
        self.error_bad = error_bad

        self.p = p
        self.r = r

        self.state = "GOOD"
    def change_state(self):

        if self.state == "GOOD":

            if random.random() < self.p:
                self.state = "BAD"

        else:

            if random.random() < self.r:
                self.state = "GOOD"
                
    def send_data(self, raw: bytes) -> bytes:

        corrupted = bytearray(raw)

        for i in range(len(corrupted)):
            for bit in range(8):

                if self.state == "GOOD":
                    error_chance = self.error_good
                else:
                    error_chance = self.error_bad

                if random.random() < error_chance:
                    corrupted[i] ^= (1 << bit)

                self.change_state()

        return bytes(corrupted)