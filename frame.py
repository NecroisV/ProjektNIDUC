from enum import IntEnum
import ipaddress


class FrameType(IntEnum):
    DATA = 1  # przesyłanie fragmentu pliku
    ACK = 2   # potwierdzenie odebrania ramki
    FIN = 3   # zakończenie transmisji
    NCK = 4   # negatywne potwierdzenie odebrania ramki


def parse_ipv4_bytes(addr: str | bytes | ipaddress.IPv4Address) -> bytes:
    if isinstance(addr, bytes):
        if len(addr) != 4:
            raise ValueError("Adres IPv4 w postaci bajtów musi mieć dokładnie 4 bajty")
        return addr
    return ipaddress.IPv4Address(str(addr)).packed


def format_ipv4_str(addr: str | bytes | ipaddress.IPv4Address) -> str:
    if isinstance(addr, ipaddress.IPv4Address):
        return str(addr)
    if isinstance(addr, bytes):
        if len(addr) != 4:
            raise ValueError("Adres IPv4 w postaci bajtów musi mieć dokładnie 4 bajty")
        return str(ipaddress.IPv4Address(addr))
    return str(ipaddress.IPv4Address(str(addr)))


class Frame:
    # Nagłówek: 4B src_ip + 4B dst_ip + 1B frame_type + 2B seq + 2B length = 13 bajtów
    HEADER_SIZE = 13
    MAX_DATA_LENGTH = 256

    def __init__(
        self,
        src_ip: str | bytes | ipaddress.IPv4Address,
        dst_ip: str | bytes | ipaddress.IPv4Address,
        frame_type: FrameType,
        seq: int,
        data: bytes,
        crc: bytes = b"",
    ):
        self._src_ip_bytes = parse_ipv4_bytes(src_ip)
        self._dst_ip_bytes = parse_ipv4_bytes(dst_ip)
        self.src_ip = format_ipv4_str(self._src_ip_bytes)
        self.dst_ip = format_ipv4_str(self._dst_ip_bytes)

        if not (0 <= seq <= 65535):
            raise ValueError("Numer sekwencyjny seq musi mieścić się w zakresie 0-65535")
        if len(data) > self.MAX_DATA_LENGTH:
            raise ValueError(f"DATA może mieć maksymalnie {self.MAX_DATA_LENGTH} bajtów")

        self.frame_type = FrameType(frame_type)
        self.seq = seq
        self.data = data
        self.crc = crc

    @property
    def length(self) -> int:
        return len(self.data)

    def to_bytes(self, detector) -> bytes:
        header_and_data = (
            self._src_ip_bytes
            + self._dst_ip_bytes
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

        src_ip = raw[0:4]
        dst_ip = raw[4:8]
        frame_type = FrameType(raw[8])
        seq = int.from_bytes(raw[9:11], "big")
        length = int.from_bytes(raw[11:13], "big")

        if length > cls.MAX_DATA_LENGTH:
            raise ValueError("Za duża długość DATA")

        data = raw[cls.HEADER_SIZE:-crc_size]
        if len(data) != length:
            raise ValueError("Niepoprawna długość DATA")

        return cls(src_ip, dst_ip, frame_type, seq, data, received_crc)
