
from frame import Frame, FrameType


class Receiver:
    def __init__(self, divider=None, address=2, sender_address=1):
        self.divider = divider

        self.address = address
        self.sender_address = sender_address

        self.expected_seq = 0
        self.last_seq = None
        self.received_data = bytearray()

    def receive(self, raw: bytes, detector):
        try:
            frame = Frame.from_bytes(raw, detector)
        except ValueError:
            print("Uszkodzona ramka")
            return None

        # Sprawdzenie adresów
        if frame.src != self.sender_address or frame.dst != self.address:
            return None

        # Stop-and-Wait wykorzystuje tylko SEQ 0 i 1
        if frame.seq not in (0, 1):
            return None

        if frame.frame_type != FrameType.DATA:
            return None

        if frame.seq == self.expected_seq:

            self.received_data.extend(frame.data)

            self.last_seq = frame.seq
            self.expected_seq = (self.expected_seq + 1) % 2

        elif frame.seq == self.last_seq:
            print("Duplikat - pomijam dane")

        else:
            return None

        ack = Frame(
            src=self.address,
            dst=self.sender_address,
            frame_type=FrameType.ACK,
            seq=frame.seq,
            data=b""
        )

        return ack.to_bytes(detector)
