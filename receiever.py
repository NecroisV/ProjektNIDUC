import ipaddress
from pathlib import Path
from frame import Frame, FrameType


def _extract_src_dst_raw(raw: bytes) -> tuple[bytes, bytes] | None:
    """Próbuje odczytać surowe 4-bajtowe adresy src i dst z ramki."""
    if len(raw) < Frame.HEADER_SIZE:
        return None
    return raw[0:4], raw[4:8]


def _parse_ipv4_safe(raw_ip: bytes) -> str | None:
    """Bezpiecznie parsuje 4 bajty jako adres IPv4 lub zwraca None."""
    try:
        return str(ipaddress.IPv4Address(raw_ip))
    except ValueError:
        return None


class Receiver:
    def __init__(
        self,
        detector,
        address: str | int | ipaddress.IPv4Address = "192.168.1.20",
        sender_address: str | int | ipaddress.IPv4Address = "192.168.1.10",
        seq_modulo: int = 2,
        verify_src: bool = True,
        send_nck: bool = True,
        output_file: str | Path = "received_data.bin",
    ):
        if seq_modulo < 2 or seq_modulo > 65536:
            raise ValueError("seq_modulo musi być z przedziału [2, 65536]")

        self.detector = detector
        self.address = str(ipaddress.IPv4Address(address))
        self.sender_address = str(ipaddress.IPv4Address(sender_address))
        self.seq_modulo = seq_modulo
        self.verify_src = verify_src
        self.send_nck = send_nck

        # Plik docelowy przypisany do danej kombinacji prawdopodobieństw / nowego przebiegu
        self.output_file = Path(output_file)
        parent = self.output_file.parent if str(self.output_file.parent) else Path(".")
        parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.output_file, "ab")

        self.expected_seq = 0
        self.last_seq: int | None = None
        self.last_type: FrameType | None = None
        self.finished = False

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

    def set_output_file(self, output_file: str | Path, truncate: bool = False):
        """Ustawia nowy plik (np. dla kolejnej kombinacji prawdopodobieństw) i otwiera go do dopisywania."""
        self.close_file()
        self.output_file = Path(output_file)
        parent = self.output_file.parent if str(self.output_file.parent) else Path(".")
        parent.mkdir(parents=True, exist_ok=True)
        mode = "wb" if truncate else "ab"
        self._file = open(self.output_file, mode)

    def reset_stats(self, output_file: str | Path | None = None, truncate: bool = False):
        self.expected_seq = 0
        self.last_seq = None
        self.last_type = None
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
        elif hasattr(self, "_file") and (self._file is None or self._file.closed):
            self.set_output_file(self.output_file, truncate=truncate)

    def mean_bad_frames(self) -> float:
        if self.total_frames == 0:
            return 0.0
        return self.bad_frames / self.total_frames

    def _is_valid_dst(self, dst_ip: str | None) -> bool:
        return dst_ip is not None and dst_ip == self.address

    def _is_valid_src(self, src_ip: str | None) -> bool:
        if not self.verify_src:
            return src_ip is not None
        return src_ip is not None and src_ip == self.sender_address

    def _build_ack(self, dst_ip: str, seq: int) -> bytes:
        self.ack_sent += 1
        ack = Frame(
            src=self.address,
            dst=dst_ip,
            frame_type=FrameType.ACK,
            seq=seq,
            data=b"",
        )
        return ack.to_bytes(self.detector)

    def _build_nck(self, dst_ip: str, seq: int) -> bytes | None:
        if not self.send_nck:
            return None
        self.nck_sent += 1
        nck = Frame(
            src=self.address,
            dst=dst_ip,
            frame_type=FrameType.NCK,
            seq=seq,
            data=b"",
        )
        return nck.to_bytes(self.detector)

    def _append_data(self, data: bytes):
        """Dopisywanie odebranych danych bezpośrednio na dysk przy każdej poprawnej ramce DATA."""
        if not data:
            return
        if self._file is None or self._file.closed:
            self._file = open(self.output_file, "ab")
        written = self._file.write(data)
        self._file.flush()
        self.bytes_written += written
        self.good_data_frames += 1

    def receive(self, raw: bytes | None, detector=None) -> bytes | None:
        active_detector = detector if detector is not None else self.detector

        if raw is None:
            self.none_frames += 1
            return None

        self.total_frames += 1

        try:
            frame = Frame.from_bytes(raw, active_detector)
        except ValueError:
            self.bad_frames += 1
            raw_addrs = _extract_src_dst_raw(raw)
            if raw_addrs is None:
                return self._build_nck(self.sender_address, self.expected_seq)

            raw_src, raw_dst = raw_addrs
            parsed_dst = _parse_ipv4_safe(raw_dst)
            parsed_src = _parse_ipv4_safe(raw_src)

            if parsed_dst is not None and not self._is_valid_dst(parsed_dst):
                self.wrong_address_frames += 1
                return None

            if parsed_src is not None and not self._is_valid_src(parsed_src):
                self.wrong_address_frames += 1
                return None

            dst_ip = parsed_src if parsed_src is not None else self.sender_address
            return self._build_nck(dst_ip, self.expected_seq)

        if not self._is_valid_dst(frame.dst) or not self._is_valid_src(frame.src):
            self.wrong_address_frames += 1
            return None

        if frame.frame_type not in (FrameType.DATA, FrameType.FIN):
            return None

        if frame.frame_type == FrameType.FIN and frame.data:
            return None

        if frame.seq == self.expected_seq:
            if self.finished and frame.frame_type == FrameType.DATA:
                return None

            if frame.frame_type == FrameType.DATA:
                self._append_data(frame.data)
            else:
                self.finished = True
                self.close_file()

            self.last_seq = frame.seq
            self.last_type = frame.frame_type
            self.expected_seq = (self.expected_seq + 1) % self.seq_modulo
            return self._build_ack(frame.src, frame.seq)

        # Duplikat (np. poprzedni ACK zaginął lub został uszkodzony)
        self.duplicate_frames += 1
        return self._build_ack(frame.src, frame.seq)

    def save_file(self, file_name: str | Path | None = None) -> Path:
        if not self.finished:
            raise RuntimeError("Transmisja nie została zakończona (brak potwierdzonej ramki FIN)")
        self.close_file()
        return Path(file_name) if file_name is not None else self.output_file
