from universal_calculations import calculate_division

class CRC:
    def __init__(self, width, polynomial):
        self.width = width  #Liczba bitów CRC, np. 4 albo 32
        self.polynomial = polynomial  #Wielomian wykorzystywany do obliczania CRC

        if polynomial.bit_length() != width + 1:
            raise ValueError("Niepoprawny stopień wielomianu")

    def calculate(self, data: bytes) -> bytes: #przyjmuje i wzraca bajty
        # Zamiana bajtów na liczbę
        data_int = int.from_bytes(data, "big")

        # Dopisanie zer do obliczenia CRC
        padded_data = data_int << self.width

        # Dzielenie wielomianowe
        remainder = calculate_division(padded_data,self.polynomial)

        # Zamiana CRC na bajty
        crc_size = (self.width + 7) // 8
        return remainder.to_bytes(crc_size, "big")
    
    def verify(self, data: bytes, received_crc: bytes) -> bool:
        calculated_crc = self.calculate(data)
        return calculated_crc == received_crc

class CRC32:
    def __init__(self):
        self.width = 32
        self.polynomial = 0xEDB88320

    def calculate(self, data: bytes) -> bytes:
        crc = 0xFFFFFFFF

        for byte in data:
            crc ^= byte

            for bit in range(8):
                if crc & 1:
                    crc = (crc >> 1) ^ self.polynomial
                else:
                    crc >>= 1

        crc ^= 0xFFFFFFFF

        return crc.to_bytes(4, "big")

    def verify(self, data: bytes, received_crc: bytes) -> bool:
        return self.calculate(data) == received_crc




    