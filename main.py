import csv
import itertools
import time
from pathlib import Path
import random
import matplotlib.pyplot as plt
import numpy as np

from channels.bsc import Bsc
from channels.gilbert_elliott import GilbertElliottChannel
from crc import CRC, CRC32
from receiever import Receiver
from transmiter import Transmitter

BASE = Path(__file__).resolve().parent


def generate_random_crc(width: int) -> CRC:
    """Losuje wielomian CRC o dokładnym stopniu `width` (bit_length == width + 1)."""
    if width < 1:
        raise ValueError("Szerokość CRC musi być >= 1")
    middle_bits = random.getrandbits(max(0, width - 1)) << 1
    polynomial = (1 << width) | middle_bits | 1
    return CRC(width, polynomial)


# ==================== KONFIGURACJA SYMULACJI ====================
FILE_NAME = BASE / "test.txt"
OUTPUT_DIR = BASE / f"received_data: {time.asctime()}"
CSV_OUTPUT_FILE = BASE / f"wyniki_symulacji: {time.asctime()}.csv"

# Wybór kanału: "GILBERT_ELLIOTT" lub "BSC"
CHANNEL_MODEL = "GILBERT_ELLIOTT"

# Długość CRC (np. 4, 8, 16, 32) — przy losowym CRC wyliczany na starcie programu
CRC_WIDTH = 8
USE_RANDOM_CRC = True

# Parametry Stop-and-Wait N (seq_modulo = 2 -> klasyczny Stop-and-Wait)
SEQ_MODULO = 8
MAX_ATTEMPTS = 11

# Parametry rozmiaru paczki i adresów IPv4
CHUNK_SIZE = 32
TRANSMITTER_IP = "192.168.1.10"
RECEIVER_IP = "192.168.1.20"

# Parametry kanału Gilberta-Elliotta
p_good_list = [0.0001, 0.0005]
p_bad_list = [0.01, 0.05]
p_gb_list = [0.0, 0.005]  # przejście GOOD -> BAD
p_bg = 0.05                 # przejście BAD -> GOOD


def build_detector():
    if USE_RANDOM_CRC:
        return generate_random_crc(CRC_WIDTH)
    if CRC_WIDTH == 32:
        return CRC32()
    return generate_random_crc(CRC_WIDTH)


def build_channel(p_good: float, p_bad: float, p_gb: float):
    if CHANNEL_MODEL == "BSC":
        return Bsc(error_chance=p_good)
    if CHANNEL_MODEL == "GILBERT_ELLIOTT":
        return GilbertElliottChannel(
            p_good=p_good,
            p_bad=p_bad,
            p_gb=p_gb,
            p_bg=p_bg,
            initial_state="GOOD",
        )
    raise ValueError(f"Nieznany model kanału: {CHANNEL_MODEL}")


def format_combo_filename(combo_idx: int, p_g: float, p_b: float, p_g2b: float, run: int) -> Path:
    """Tworzy nazwę pliku dla danej kombinacji prawdopodobieństw (nowy numer + parametry)."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    return OUTPUT_DIR / f"combo_{combo_idx:03d}_pg={p_g}_pb={p_b}_pgb={p_g2b}_pbg={p_bg}_run={run}.txt"


def run_simulation(runs: int = 20, show_plots: bool = True):
    detector = build_detector()
    print(
        f"Start | Kanał: {CHANNEL_MODEL} | CRC-{detector.width} "
        f"(poly={hex(detector.polynomial)}) | Stop-and-Wait N={SEQ_MODULO} | "
        f"{TRANSMITTER_IP} -> {RECEIVER_IP}"
    )

    param_table = list(itertools.product(p_good_list, p_bad_list, p_gb_list))
    labels = []
    csv_rows = []
    mean_retx_list = []
    mean_failed_list = []
    mean_bad_rx_list = []
    mean_dup_rx_list = []
    mean_nck_list = []

    for combo_idx, (p_g, p_b, p_g2b) in enumerate(param_table, start=1):

        retx_runs = []
        failed_runs = []
        bad_rx_runs = []
        dup_rx_runs = []
        nck_runs = []
        all_ok_runs = 0

        for run in range(runs):
            combo_file = format_combo_filename(combo_idx, p_g, p_b, p_g2b, run)
            if combo_file.exists():
                combo_file.unlink()
            receiver = Receiver(
                detector=detector,
                address=RECEIVER_IP,
                sender_address=TRANSMITTER_IP,
                seq_modulo=SEQ_MODULO,
                verify_src=True,
                send_nck=True,
                output_file=combo_file,
            )
            channel = build_channel(p_g, p_b, p_g2b)
            transmitter = Transmitter(
                address=TRANSMITTER_IP,
                chunk_size=CHUNK_SIZE,
                detector=detector,
                channel=channel,
                receiver=receiver,
                max_attempts=MAX_ATTEMPTS,
                seq_modulo=SEQ_MODULO,
                verbose=False,
            )

            ok = transmitter.start_transmitting(FILE_NAME, dst_ip=RECEIVER_IP)
            receiver.close_file()
            if ok and receiver.finished:
                all_ok_runs += 1

            retx_runs.append(transmitter.mean_retransmissions())
            failed_runs.append(transmitter.failed_frames)
            bad_rx_runs.append(receiver.mean_bad_frames())
            dup_rx_runs.append(receiver.duplicate_frames)
            nck_runs.append(receiver.nck_sent)

        mean_retx = float(np.mean(retx_runs))
        mean_failed = float(np.mean(failed_runs))
        mean_bad_rx = float(np.mean(bad_rx_runs))
        mean_dup_rx = float(np.mean(dup_rx_runs))
        mean_nck = float(np.mean(nck_runs))

        label = f"#{combo_idx}\npg={p_g}\npb={p_b}\npgb={p_g2b}"
        labels.append(label)
        mean_retx_list.append(mean_retx)
        mean_failed_list.append(mean_failed)
        mean_bad_rx_list.append(mean_bad_rx)
        mean_dup_rx_list.append(mean_dup_rx)
        mean_nck_list.append(mean_nck)

        csv_rows.append({
            "combo_id": combo_idx,
            "output_file": str(combo_file.name),
            "channel_model": CHANNEL_MODEL,
            "src_ip": TRANSMITTER_IP,
            "dst_ip": RECEIVER_IP,
            "crc_width": detector.width,
            "crc_polynomial_hex": hex(detector.polynomial),
            "seq_modulo": SEQ_MODULO,
            "max_attempts": MAX_ATTEMPTS,
            "p_good": p_g,
            "p_bad": p_b,
            "p_gb": p_g2b,
            "p_bg": p_bg,
            "success_rate": round(all_ok_runs / runs, 6),
            "mean_retransmissions": round(mean_retx, 6),
            "mean_failed_frames": round(mean_failed, 6),
            "mean_bad_rx_ratio": round(mean_bad_rx, 6),
            "mean_duplicate_rx": round(mean_dup_rx, 6),
            "mean_nck_sent": round(mean_nck, 6),
        })

        print(
            f"#{combo_idx:03d} | pg={p_g} | pb={p_b} | p_gb={p_g2b} | "
            f"ok={all_ok_runs}/{runs} | śr. retx={mean_retx:.3f} | "
            f"nieudane={mean_failed:.3f} | złe RX={mean_bad_rx:.3f} | "
            f"duplikaty={mean_dup_rx:.1f} | NCK={mean_nck:.1f}"
        )

    with open(CSV_OUTPUT_FILE, mode="w", newline="", encoding="utf-8") as csv_file:
        fieldnames = [
            "combo_id",
            "output_file",
            "channel_model",
            "src_ip",
            "dst_ip",
            "crc_width",
            "crc_polynomial_hex",
            "seq_modulo",
            "max_attempts",
            "p_good",
            "p_bad",
            "p_gb",
            "p_bg",
            "success_rate",
            "mean_retransmissions",
            "mean_failed_frames",
            "mean_bad_rx_ratio",
            "mean_duplicate_rx",
            "mean_nck_sent",
        ]
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"Zapisano wyniki do: {CSV_OUTPUT_FILE}")

    if show_plots:
        x = np.arange(len(labels))
        fig, axes = plt.subplots(5, 1, figsize=(max(10, len(labels) * 1.1), 14), sharex=True)

        axes[0].plot(x, mean_retx_list, marker="o")
        axes[0].set_ylabel("Śr. retransmisji")
        axes[0].set_title(
            f"{CHANNEL_MODEL} | Stop-and-Wait N={SEQ_MODULO} | "
            f"CRC-{detector.width} ({hex(detector.polynomial)})"
        )
        axes[0].grid(True)

        axes[1].plot(x, mean_failed_list, marker="s")
        axes[1].set_ylabel("Śr. nieudanych")
        axes[1].grid(True)

        axes[2].plot(x, mean_bad_rx_list, marker="^")
        axes[2].set_ylabel("Śr. złych RX")
        axes[2].grid(True)

        axes[3].plot(x, mean_dup_rx_list, marker="d")
        axes[3].set_ylabel("Śr. duplikatów RX")
        axes[3].grid(True)

        axes[4].plot(x, mean_nck_list, marker="x")
        axes[4].set_ylabel("Śr. wysłanych NCK")
        axes[4].set_xticks(x)
        axes[4].set_xticklabels(labels)
        axes[4].grid(True)

        plt.tight_layout()
        plt.show()


if __name__ == "__main__":
    run_simulation(runs=20, show_plots=True)
