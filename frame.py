from enum import IntEnum


class FrameType(IntEnum):
    DATA = 1  # przesyłanie fragmentu pliku
    ACK = 2   # potwierdzenie odebrania ramki
    FIN = 3   # zakończenie transmisji
    NCK = 4   # negatywne potwierdzenie odebrania ramki


class Frame:
    # Nagłówek: 1B src + 1B dst + 1B frame_type + 2B seq + 2B length = 7 bajtów
    HEADER_SIZE = 7
    MAX_DATA_LENGTH = 256

    def __init__(self, src: int, dst: int, frame_type: FrameType, seq: int, data: bytes, crc: bytes = b""):
        if not (0 <= src <= 255 and 0 <= dst <= 255):
            raise ValueError("Adresy src i dst muszą mieścić się w zakresie 0-255")
        if not (0 <= seq <= 65535):
            raise ValueError("Numer sekwencyjny seq musi mieścić się w zakresie 0-65535")
        if len(data) > self.MAX_DATA_LENGTH:
            raise ValueError(f"DATA może mieć maksymalnie {self.MAX_DATA_LENGTH} bajtów")

        self.src = src
        self.dst = dst
        self.frame_type = FrameType(frame_type)
        self.seq = seq
        self.data = data
        self.crc = crc

    @property
    def length(self) -> int:
        return len(self.data)

    def to_bytes(self, detector) -> bytes:
        header_and_data = (
            self.src.to_bytes(1, "big")
            + self.dst.to_bytes(1, "big")
            + int(self.frame_type).to_bytes(1, "big")
            + self.seq.to_bytes(2, "big")
            + self.length.to_bytes(2, "big")
            + self.data
        )
        crc = detector.calculate(header_and_data)
        self.crc = crc
        return header_and_data + crc

    @classmethod
    def from_bytes(cls, raw: bytes | None, detector) -> "Frame":
        if raw is None:
            raise ValueError("Brak danych (ramka utracona)")

        crc_size = (detector.width + 7) // 8
        if len(raw) < cls.HEADER_SIZE + crc_size:
            raise ValueError("Ramka jest za krótka")

        data_without_crc = raw[:-crc_size]
        received_crc = raw[-crc_size:]

        if not detector.verify(data_without_crc, received_crc):
            raise ValueError("Niepoprawne CRC")

        src = raw[0]
        dst = raw[1]
        frame_type = FrameType(raw[2])
        seq = int.from_bytes(raw[3:5], "big")
        length = int.from_bytes(raw[5:7], "big")

        if length > cls.MAX_DATA_LENGTH:
            raise ValueError("Za duża długość DATA")

        data = raw[cls.HEADER_SIZE:-crc_size]
        if len(data) != length:
            raise ValueError("Niepoprawna długość DATA")

        return cls(src, dst, frame_type, seq, data, received_crc)
