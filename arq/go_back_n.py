from arq.window_arq import WindowARQ, WindowReceiver


class GoBackNReceiver(WindowReceiver):

    def receive(self, raw, detector):

        frame = self.read_frame(raw, detector)

        if frame is None:
            return None

        if (
            not self.finished
            and frame.seq == self.expected_seq
        ):
            self.deliver(frame)

        if self.expected_seq == 0:
            return None

        return self.make_ack(
            self.expected_seq - 1,
            detector
        )


class GoBackN(WindowARQ):

    def mark_ack(self, acked, base, ack):

        acked.update(range(base, ack + 1))