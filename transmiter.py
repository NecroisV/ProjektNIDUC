from contextlib import closing
import ipaddress
from frame import Frame, FrameType


class Transmitter:
    def __init__(
        self,
        address: str | int | ipaddress.IPv4Address = "192.168.1.10",
        chunk_size: int = 32,
        detector=None,
        channel=None,
        receiver=None,
        max_attempts: int = 10,
        seq_modulo: int = 2,
        verbose: bool = False,
    ):
        if not 1 <= chunk_size <= 256:
            raise ValueError("Rozmiar fragmentu musi wynosić 1-256 bajtów")
        if max_attempts < 1:
            raise ValueError("Limit prób musi być dodatni")
        if seq_modulo < 2 or seq_modulo > 65536:
            raise ValueError("seq_modulo musi być z przedziału [2, 65536]")

        self.address = str(ipaddress.IPv4Address(address))
        self.chunk_size = chunk_size
        self.detector = detector
        self.channel = channel
        self.receiver = receiver
        self.max_attempts = max_attempts
        self.seq_modulo = seq_modulo
        self.verbose = verbose

        # Stan Stop-and-Wait
        self.seq = 0

        # Statystyki transmisji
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

    def read_chunks(self, file_name):
        with open(file_name, "rb") as file:
            while True:
                chunk = file.read(self.chunk_size)
                if not chunk:
                    break
                yield chunk

    def _classify_response(
        self, raw_resp: bytes | None, expected_seq: int, expected_src: str, expected_dst: str
    ) -> str:
        if raw_resp is None:
            return "NO_RESPONSE"
        try:
            resp = Frame.from_bytes(raw_resp, self.detector)
        except ValueError:
            return "CORRUPT_RESPONSE"

        if resp.src != expected_src or resp.dst != expected_dst:
            self.wrong_address_responses += 1
            return "WRONG_ADDR"

        if resp.frame_type == FrameType.ACK and resp.seq == expected_seq and resp.data == b"":
            return "ACK"

        if resp.frame_type == FrameType.NCK and resp.data == b"":
            return "NCK"

        return "INVALID_FRAME"

    def send_frame_stop_and_wait(
        self,
        data: bytes,
        frame_type: FrameType = FrameType.DATA,
        dst_ip: str | None = None,
        channel=None,
        receiver=None,
        detector=None,
    ) -> bool:
        active_channel = channel if channel is not None else self.channel
        active_receiver = receiver if receiver is not None else self.receiver
        active_detector = detector if detector is not None else self.detector

        if active_channel is None or active_receiver is None or active_detector is None:
            raise ValueError("Transmitter wymaga ustawionych obiektów channel, receiver oraz detector")

        dst = (
            str(ipaddress.IPv4Address(dst_ip))
            if dst_ip is not None
            else active_receiver.address
        )

        frame = Frame(
            src=self.address,
            dst=dst,
            frame_type=frame_type,
            seq=self.seq,
            data=data,
        )
        raw = frame.to_bytes(active_detector)

        for attempt in range(1, self.max_attempts + 1):
            self.attempts += 1
            if attempt > 1:
                self.retransmissions += 1

            if self.verbose:
                print(f"SEQ={self.seq}, próba {attempt}/{self.max_attempts}")

            # 1. Ramka DATA/FIN idzie przez kanał (BSC lub Gilbert-Elliott) do odbiornika
            received_raw = active_channel.send_data(raw)

            # 2. Odbiornik weryfikuje adresy, CRC, seq i duplikaty, zwracając ACK / NCK / None
            reply_raw = active_receiver.receive(received_raw, active_detector)
            if reply_raw is None:
                continue

            # 3. Odpowiedź (ACK / NCK) wraca przez ten sam kanał do nadajnika
            received_reply_raw = active_channel.send_data(reply_raw)
            status = self._classify_response(
                received_reply_raw,
                expected_seq=self.seq,
                expected_src=dst,
                expected_dst=self.address,
            )

            if status == "ACK":
                if self.verbose:
                    print(f"Otrzymano poprawne ACK dla SEQ={self.seq}")
                self.seq = (self.seq + 1) % self.seq_modulo
                return True
            if status == "NCK":
                self.nck_received += 1

        self.failed_frames += 1
        self.seq = (self.seq + 1) % self.seq_modulo
        if self.verbose:
            print(f"Nie udało się wysłać ramki SEQ={frame.seq} po {self.max_attempts} próbach")
        return False

    def start_transmitting(
        self,
        file_name,
        dst_ip: str | None = None,
        channel=None,
        receiver=None,
        detector=None,
    ) -> bool:
        with closing(self.read_chunks(file_name)) as chunks:
            for chunk in chunks:
                if not self.send_frame_stop_and_wait(
                    chunk,
                    FrameType.DATA,
                    dst_ip=dst_ip,
                    channel=channel,
                    receiver=receiver,
                    detector=detector,
                ):
                    return False

        return self.send_frame_stop_and_wait(
            b"",
            FrameType.FIN,
            dst_ip=dst_ip,
            channel=channel,
            receiver=receiver,
            detector=detector,
        )
