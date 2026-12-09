from contextlib import closing
from itertools import islice
from frame import Frame, FrameType
from receiever import Receiver


class WindowReceiver(Receiver):

    def read_frame(self, raw, detector):

        try:
            frame = Frame.from_bytes(raw, detector)
        except ValueError:
            return None

        if (
            frame.src != self.sender_address
            or frame.dst != self.address
            or frame.frame_type not in (
                FrameType.DATA, FrameType.FIN
            )
            or (
                frame.frame_type == FrameType.FIN
                and frame.data
            )
        ):
            return None

        return frame

    def deliver(self, frame):

        if frame.frame_type == FrameType.DATA:
            self.received_data.extend(frame.data)
        else:
            self.finished = True

        self.expected_seq += 1

    def make_ack(self, seq, detector):

        ack = Frame(
            src=self.address,
            dst=self.sender_address,
            frame_type=FrameType.ACK,
            seq=seq,
            data=b""
        )

        return ack.to_bytes(detector)
    
class WindowARQ:

    def __init__(
        self, transmitter, receiver, channel,
        detector, window_size=4,
        max_attempts=100, verbose=False
    ):

        if not 1 <= window_size <= 65536 or max_attempts < 1:
            raise ValueError("Niepoprawne okno lub limit prób")

        self.transmitter = transmitter
        self.receiver = receiver
        self.channel = channel
        self.detector = detector

        self.window_size = window_size
        self.max_attempts = max_attempts
        self.verbose = verbose

        self.attempts = 0
        self.retransmissions = 0

    def send_frame(self, raw):

        received = self.channel.send_data(raw)

        ack_raw = self.receiver.receive(
            received, self.detector
        )

        if ack_raw is None:
            return None

        try:
            ack = Frame.from_bytes(
                self.channel.send_data(ack_raw),
                self.detector
            )

        except ValueError:
            return None

        if (
            ack.frame_type != FrameType.ACK
            or ack.data != b""
            or ack.src != self.receiver.address
            or ack.dst != self.transmitter.address
        ):
            return None

        return ack.seq

    def send_file(self, file_name):

        with closing(
            self.transmitter.start_transmitting(file_name)
        ) as chunks:

            parts = list(islice(chunks, 65536))

        if len(parts) == 65536:
            raise ValueError("Za dużo ramek dla 16-bitowego SEQ")

        frames = [
            Frame(
                self.transmitter.address,
                self.receiver.address,
                FrameType.DATA,
                seq,
                data
            ).to_bytes(self.detector)

            for seq, data in enumerate(parts)
        ]

        frames.append(
            Frame(
                self.transmitter.address,
                self.receiver.address,
                FrameType.FIN,
                len(parts),
                b""
            ).to_bytes(self.detector)
        )

        base = 0
        acked = set()
        counts = [0] * len(frames)

        while base < len(frames):

            end = min(
                base + self.window_size,
                len(frames)
            )

            pending = [
                seq for seq in range(base, end)
                if seq not in acked
            ]

            if any(
                counts[seq] >= self.max_attempts
                for seq in pending
            ):
                return False

            acks = []

            for seq in pending:

                self.attempts += 1

                if counts[seq] > 0:
                    self.retransmissions += 1

                counts[seq] += 1

                if self.verbose:
                    print(
                        "Wysyłam SEQ:", seq,
                        "próba:", counts[seq]
                    )

                ack = self.send_frame(frames[seq])

                if ack is not None and base <= ack < end:
                    acks.append(ack)

            for ack in acks:
                self.mark_ack(acked, base, ack)

            while base in acked:
                base += 1

        return True