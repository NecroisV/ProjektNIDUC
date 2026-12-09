import random
#CZEGO BRAKUJE
#STATYSTYK
#ZABEPOECZENIE PRZED BŁĘDAMI
#DRUGI MODEL GILBER-ELLIOTT

class Bsc:
  def __init__(self, error_chance):
    if not 0 <= error_chance <= 1:
        raise ValueError("Prawdopodobieństwo musi wynosić od 0 do 1")

    self.error_chance = error_chance

  def send_data(self, raw: bytes) -> bytes:
    corrupted = bytearray(raw)
    #Bity przed transmisją
    #print("\nPRZED BSC:")
    #print(" ".join(f"{byte:08b}" for byte in raw))
    
    for i in range(len(corrupted)):
            for bit in range(8):
                if random.random() < self.error_chance:
                    corrupted[i] ^= (1 << bit)

    # Bity po transmisji
    #print("PO BSC:")
    #print(" ".join(f"{byte:08b}" for byte in corrupted))
    return bytes(corrupted)