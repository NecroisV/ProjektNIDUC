from enum import Enum
from pathlib import Path
from frame import Frame, FrameType, format_ipv4_str


class ARQMode(str, Enum):
    STOP_AND_WAIT = "stop_and_wait"
    GO_BACK_N = "go_back_n"
    SELECTIVE_REPEAT = "selective_repeat"


class Receiver:
    def __init__(
        self,
        detector=None,
        ip: str = "192.168.1.2",
        sender_ip: str = "192.168.1.1",
        mode: str | ARQMode = ARQMode.STOP_AND_WAIT,
        window_size: int = 4,
        seq_modulo: int = 2,
        send_nck: bool = False,
        output_file: str | Path | None = None,
    ):
        self.mode = ARQMode(mode)
        if not 1 <= window_size <= 65536:
            raise ValueError("Niepoprawny rozmiar okna")
        if not 2 <= seq_modulo <= 65536:
            raise ValueError("seq_modulo musi być z przedziału [2, 65536]")

        self.detector = detector
        self.ip = format_ipv4_str(ip)
        self.sender_ip = format_ipv4_str(sender_ip)
        self.window_size = 1 if self.mode == ARQMode.STOP_AND_WAIT else window_size
        self.seq_modulo = 2 if self.mode == ARQMode.STOP_AND_WAIT else seq_modulo
        self.send_nck = send_nck

        self.expected_seq = 0
        self.last_seq: int | None = None
        self.last_type: FrameType | None = None
        self.received_data = bytearray()
        self.buffer: dict[int, Frame] = {}
        self.finished = False

        self.output_file: Path | None = None
        self._file = None
        if output_file is not None:
            self.set_output_file(output_file, truncate=True)

        # Statystyki
        self.total_frames = 0
        self.bad_frames = 0
        self.none_frames = 0
        self.duplicate_frames = 0
        self.wrong_address_frames = 0
        self.ack_sent = 0
        self.nck_sent = 0
        self.good_data_frames = 0
        self.bytes_written = 0

    def __del__(self):
        try:
            self.close_file()
        except Exception:
            pass

    def close_file(self):
        if hasattr(self, "_file") and self._file is not None and not self._file.closed:
            self._file.flush()
            self._file.close()

    def set_output_file(self, output_file: str | Path, truncate: bool = True):
        self.close_file()
        self.output_file = Path(output_file)
        parent = self.output_file.parent if str(self.output_file.parent) else Path(".")
        parent.mkdir(parents=True, exist_ok=True)
        mode = "wb" if truncate else "ab"
        self._file = open(self.output_file, mode)

    def reset_stats(self, output_file: str | Path | None = None, truncate: bool = True):
        self.expected_seq = 0
        self.last_seq = None
        self.last_type = None
        self.received_data.clear()
        self.buffer.clear()
        self.finished = False

        self.total_frames = 0
        self.bad_frames = 0
        self.none_frames = 0
        self.duplicate_frames = 0
        self.wrong_address_frames = 0
        self.ack_sent = 0
        self.nck_sent = 0
        self.good_data_frames = 0
        self.bytes_written = 0

        if output_file is not None:
            self.set_output_file(output_file, truncate=truncate)
        elif self.output_file is not None and (self._file is None or self._file.closed):
            self.set_output_file(self.output_file, truncate=truncate)

    def mean_bad_frames(self) -> float:
        if self.total_frames == 0:
            return 0.0
        return self.bad_frames / self.total_frames

    def _make_ack(self, seq: int, detector) -> bytes:
        self.ack_sent += 1
        ack = Frame(
            src_ip=self.ip,
            dst_ip=self.sender_ip,
            frame_type=FrameType.ACK,
            seq=seq,
            data=b"",
        )
        return ack.to_bytes(detector)

    def _make_nck(self, seq: int, detector) -> bytes | None:
        if not self.send_nck:
            return None
        self.nck_sent += 1
        nck = Frame(
            src_ip=self.ip,
            dst_ip=self.sender_ip,
            frame_type=FrameType.NCK,
            seq=seq,
            data=b"",
        )
        return nck.to_bytes(detector)

    def _read_frame(self, raw: bytes | None, detector) -> Frame | None:
        if raw is None:
            self.none_frames += 1
            return None

        self.total_frames += 1

        try:
            frame = Frame.from_bytes(raw, detector)
        except ValueError:
            self.bad_frames += 1
            return None

        if frame.src_ip != self.sender_ip or frame.dst_ip != self.ip:
            self.wrong_address_frames += 1
            return None

        if frame.frame_type not in (FrameType.DATA, FrameType.FIN):
            return None

        if frame.frame_type == FrameType.FIN and frame.data:
            return None

        if self.mode == ARQMode.STOP_AND_WAIT and frame.seq not in (0, 1):
            return None

        return frame

    def _deliver(self, frame: Frame):
        if frame.frame_type == FrameType.DATA:
            self.received_data.extend(frame.data)
            self.good_data_frames += 1
            if frame.data:
                if self.output_file is not None and (self._file is None or self._file.closed):
                    self._file = open(self.output_file, "ab")
                if self._file is not None:
                    written = self._file.write(frame.data)
                    self._file.flush()
                    self.bytes_written += written
        else:
            self.finished = True
            self.close_file()

        if self.mode == ARQMode.STOP_AND_WAIT:
            self.last_seq = frame.seq
            self.last_type = frame.frame_type
            self.expected_seq = (self.expected_seq + 1) % self.seq_modulo
        else:
            self.expected_seq += 1

    def receive(self, raw: bytes | None, detector=None) -> bytes | None:
        active_detector = detector if detector is not None else self.detector
        if active_detector is None:
            raise ValueError("Receiver wymaga ustawionego detektora CRC")

        frame = self._read_frame(raw, active_detector)
        if frame is None:
            if raw is not None and self.send_nck:
                nck_seq = max(0, self.expected_seq - 1) if self.mode == ARQMode.GO_BACK_N else self.expected_seq
                return self._make_nck(nck_seq, active_detector)
            return None

        if self.mode == ARQMode.STOP_AND_WAIT:
            return self._receive_stop_and_wait(frame, active_detector)
        if self.mode == ARQMode.GO_BACK_N:
            return self._receive_go_back_n(frame, active_detector)
        return self._receive_selective_repeat(frame, active_detector)

    def _receive_stop_and_wait(self, frame: Frame, detector) -> bytes | None:
        if frame.seq == self.expected_seq:
            if self.finished and frame.frame_type == FrameType.DATA:
                return None
            self._deliver(frame)
            return self._make_ack(frame.seq, detector)

        if frame.seq == self.last_seq and frame.frame_type == self.last_type:
            self.duplicate_frames += 1
            return self._make_ack(frame.seq, detector)

        return None

    def _receive_go_back_n(self, frame: Frame, detector) -> bytes | None:
        if not self.finished and frame.seq == self.expected_seq:
            self._deliver(frame)
        elif frame.seq < self.expected_seq:
            self.duplicate_frames += 1

        if self.expected_seq == 0:
            return None

        return self._make_ack(self.expected_seq - 1, detector)

    def _receive_selective_repeat(self, frame: Frame, detector) -> bytes | None:
        seq = frame.seq

        if seq < self.expected_seq:
            self.duplicate_frames += 1
            expected_type = (
                FrameType.FIN
                if self.finished and seq == self.expected_seq - 1
                else FrameType.DATA
            )
            if frame.frame_type == expected_type:
                return self._make_ack(seq, detector)
            return None

        if self.finished or seq >= self.expected_seq + self.window_size:
            return None

        self.buffer.setdefault(seq, frame)

        while not self.finished and self.expected_seq in self.buffer:
            self._deliver(self.buffer.pop(self.expected_seq))

        return self._make_ack(seq, detector)

    def save_file(self, file_name: str | Path) -> Path:
        self.close_file()
        target = Path(file_name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bytes(self.received_data))
        return target
