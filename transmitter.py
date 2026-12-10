from contextlib import closing
from itertools import islice
from frame import Frame, FrameType, format_ipv4_str
from receiver import ARQMode


class Transmitter:
    def __init__(
        self,
        ip: str = "192.168.1.1",
        dst_ip: str = "192.168.1.2",
        chunk_size: int = 32,
        mode: str | ARQMode = ARQMode.STOP_AND_WAIT,
        channel=None,
        receiver=None,
        detector=None,
        window_size: int = 4,
        max_attempts: int = 100,
        seq_modulo: int = 2,
        verbose: bool = False,
    ):
        if not 1 <= chunk_size <= 256:
            raise ValueError("Rozmiar fragmentu musi wynosić 1-256 bajtów")
        if not 1 <= window_size <= 65536 or max_attempts < 1:
            raise ValueError("Niepoprawne okno lub limit prób")
        if not 2 <= seq_modulo <= 65536:
            raise ValueError("seq_modulo musi być z przedziału [2, 65536]")

        self.mode = ARQMode(mode)
        self.ip = format_ipv4_str(ip)
        self.dst_ip = format_ipv4_str(dst_ip)
        self.chunk_size = chunk_size
        self.channel = channel
        self.receiver = receiver
        self.detector = detector
        self.window_size = 1 if self.mode == ARQMode.STOP_AND_WAIT else window_size
        self.max_attempts = max_attempts
        self.seq_modulo = 2 if self.mode == ARQMode.STOP_AND_WAIT else seq_modulo
        self.verbose = verbose

        self.seq = 0
        self.attempts = 0
        self.retransmissions = 0
        self.failed_frames = 0
        self.nck_received = 0
        self.wrong_address_responses = 0

    def reset_stats(self):
        self.seq = 0
        self.attempts = 0
        self.retransmissions = 0
        self.failed_frames = 0
        self.nck_received = 0
        self.wrong_address_responses = 0

    def mean_retransmissions(self) -> float:
        if self.attempts == 0:
            return 0.0
        return self.retransmissions / self.attempts

    def start_transmitting(self, file_name):
        with open(file_name, "rb") as file:
            while True:
                chunk = file.read(self.chunk_size)
                if not chunk:
                    break
                yield chunk

    def _exchange_frame(self, raw: bytes, active_channel, active_receiver, active_detector) -> int | None:
        received = active_channel.send_data(raw)
        reply_raw = active_receiver.receive(received, active_detector)
        if reply_raw is None:
            return None

        reply_back = active_channel.send_data(reply_raw)
        try:
            resp = Frame.from_bytes(reply_back, active_detector)
        except ValueError:
            return None

        if (
            resp.data != b""
            or resp.src_ip != active_receiver.ip
            or resp.dst_ip != self.ip
        ):
            self.wrong_address_responses += 1
            return None

        if resp.frame_type == FrameType.NCK:
            self.nck_received += 1
            return None

        if resp.frame_type != FrameType.ACK:
            return None

        return resp.seq

    def send(
        self,
        data: bytes,
        frame_type: FrameType = FrameType.DATA,
        channel=None,
        receiver=None,
        detector=None,
    ) -> bool:
        active_channel = channel if channel is not None else self.channel
        active_receiver = receiver if receiver is not None else self.receiver
        active_detector = detector if detector is not None else self.detector

        if active_channel is None or active_receiver is None or active_detector is None:
            raise ValueError("Transmitter wymaga ustawionych channel, receiver oraz detector")

        target_ip = active_receiver.ip if hasattr(active_receiver, "ip") else self.dst_ip

        raw = Frame(
            src_ip=self.ip,
            dst_ip=target_ip,
            frame_type=frame_type,
            seq=self.seq,
            data=data,
        ).to_bytes(active_detector)

        for attempt in range(1, self.max_attempts + 1):
            self.attempts += 1
            if attempt > 1:
                self.retransmissions += 1

            if self.verbose:
                print(f"[{self.mode.value}] SEQ={self.seq}, próba={attempt}/{self.max_attempts}")

            ack_seq = self._exchange_frame(raw, active_channel, active_receiver, active_detector)
            if ack_seq == self.seq:
                self.seq = (self.seq + 1) % self.seq_modulo
                return True

        self.failed_frames += 1
        return False

    def send_file(
        self,
        file_name,
        channel=None,
        receiver=None,
        detector=None,
    ) -> bool:
        active_channel = channel if channel is not None else self.channel
        active_receiver = receiver if receiver is not None else self.receiver
        active_detector = detector if detector is not None else self.detector

        if active_channel is None or active_receiver is None or active_detector is None:
            raise ValueError("Transmitter wymaga ustawionych channel, receiver oraz detector")

        if self.mode == ARQMode.STOP_AND_WAIT:
            return self._send_stop_and_wait(file_name, active_channel, active_receiver, active_detector)
        return self._send_windowed(file_name, active_channel, active_receiver, active_detector)

    def _send_stop_and_wait(self, file_name, active_channel, active_receiver, active_detector) -> bool:
        self.seq = 0
        with closing(self.start_transmitting(file_name)) as chunks:
            for chunk in chunks:
                if not self.send(chunk, FrameType.DATA, active_channel, active_receiver, active_detector):
                    return False

        return self.send(b"", FrameType.FIN, active_channel, active_receiver, active_detector)

    def _send_windowed(self, file_name, active_channel, active_receiver, active_detector) -> bool:
        with closing(self.start_transmitting(file_name)) as chunks:
            parts = list(islice(chunks, 65536))

        if len(parts) == 65536:
            raise ValueError("Za dużo ramek dla 16-bitowego SEQ")

        target_ip = active_receiver.ip if hasattr(active_receiver, "ip") else self.dst_ip

        frames = [
            Frame(
                self.ip,
                target_ip,
                FrameType.DATA,
                seq,
                data,
            ).to_bytes(active_detector)
            for seq, data in enumerate(parts)
        ]
        frames.append(
            Frame(
                self.ip,
                target_ip,
                FrameType.FIN,
                len(parts),
                b"",
            ).to_bytes(active_detector)
        )

        base = 0
        acked: set[int] = set()
        counts = [0] * len(frames)

        while base < len(frames):
            end = min(base + self.window_size, len(frames))
            pending = [seq for seq in range(base, end) if seq not in acked]

            if any(counts[seq] >= self.max_attempts for seq in pending):
                self.failed_frames += sum(1 for seq in pending if counts[seq] >= self.max_attempts)
                return False

            acks: list[int] = []
            for seq in pending:
                self.attempts += 1
                if counts[seq] > 0:
                    self.retransmissions += 1
                counts[seq] += 1

                if self.verbose:
                    print(f"[{self.mode.value}] Wysyłam SEQ={seq}, próba={counts[seq]}")

                ack = self._exchange_frame(frames[seq], active_channel, active_receiver, active_detector)
                if ack is not None and base <= ack < end:
                    acks.append(ack)

            for ack in acks:
                if self.mode == ARQMode.GO_BACK_N:
                    acked.update(range(base, ack + 1))
                else:
                    acked.add(ack)

            while base in acked:
                base += 1

        return True
