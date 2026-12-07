from contextlib import closing
from frame import Frame, FrameType


class StopAndWait:
    def __init__(self, transmitter, receiver, channel,
                 detector, max_attempts=5, verbose=True):

        self.transmitter = transmitter
        self.receiver = receiver
        self.channel = channel
        self.detector = detector

        if max_attempts < 1:
            raise ValueError("Limit prób musi być dodatni")

        self.seq = 0

        self.max_attempts = max_attempts
        self.verbose = verbose

        self.attempts = 0
        self.retransmissions = 0

    def send(self, data: bytes, frame_type=FrameType.DATA):

        src = self.transmitter.address if self.transmitter is not None else 1
        dst = self.receiver.address

        frame = Frame(
            src=src,
            dst=dst,
            frame_type=frame_type,
            seq=self.seq,
            data=data
        )

        raw = frame.to_bytes(self.detector)

        for attempt in range(1, self.max_attempts + 1):

            self.attempts += 1

            if attempt > 1:
                self.retransmissions += 1

            if self.verbose:
                print("Próba:", attempt)

            # Wysyłanie ramki przez BSC
            received_raw = self.channel.send_data(raw)

            # Odbiornik sprawdza ramkę i tworzy ACK
            ack_raw = self.receiver.receive(
                received_raw,
                self.detector
            )

            if ack_raw is None:
                print("Brak ACK")
                continue

            # ACK wraca przez BSC
            received_ack_raw = self.channel.send_data(ack_raw)

            try:
                ack = Frame.from_bytes(
                    received_ack_raw,
                    self.detector
                )
            except ValueError:
                print("Uszkodzone ACK - powtórz")
                continue

            # Sprawdzanie poprawności ACK
            if (
                ack.frame_type != FrameType.ACK
                or ack.seq != self.seq
                or ack.src != dst
                or ack.dst != src
                or ack.data != b""
            ):
                print("Nieprawidłowe ACK - powtórz")
                continue

            if self.verbose:
                print("Otrzymano ACK dla SEQ =", self.seq)

            self.seq = (self.seq + 1) % 2

            return True

        print("Nie udało się wysłać ramki")
        return False

    def send_file(self, file_name):

        with closing(self.transmitter.start_transmitting(file_name)) as chunks:

            for chunk in chunks:

                if not self.send(chunk):
                    return False

        return self.send(b"", FrameType.FIN)
