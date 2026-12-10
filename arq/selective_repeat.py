from frame import FrameType
from arq.window_arq import WindowARQ, WindowReceiver


class SelectiveRepeatReceiver(WindowReceiver):

    def __init__(
        self, address=2, sender_address=1,
        window_size=4
    ):

        super().__init__(
            address=address,
            sender_address=sender_address
        )

        if not 1 <= window_size <= 65536:
            raise ValueError("Niepoprawny rozmiar okna")

        self.window_size = window_size
        self.buffer = {}

    def receive(self, raw, detector):

        frame = self.read_frame(raw, detector)

        if frame is None:
            return None

        seq = frame.seq

        if seq < self.expected_seq:

            expected_type = (
                FrameType.FIN
                if self.finished and seq == self.expected_seq - 1
                else FrameType.DATA
            )

            if frame.frame_type == expected_type:
                return self.make_ack(seq, detector)

            return None

        if (
            self.finished
            or seq >= self.expected_seq + self.window_size
        ):
            return None

        self.buffer.setdefault(seq, frame)

        while (
            not self.finished
            and self.expected_seq in self.buffer
        ):

            self.deliver(
                self.buffer.pop(self.expected_seq)
            )

        return self.make_ack(seq, detector)


class SelectiveRepeat(WindowARQ):

    def mark_ack(self, acked, base, ack):

        acked.add(ack)