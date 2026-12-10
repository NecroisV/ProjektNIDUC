import csv
import itertools
from pathlib import Path
import random
import time
import matplotlib.pyplot as plt
import numpy as np

from channels.bsc import Bsc
from channels.gilbert_elliott import GilbertElliottChannel
from crc import CRC, CRC32
from receiver import Receiver
from transmitter import Transmitter

BASE = Path(__file__).resolve().parent

FILE_NAME = BASE / "test.txt"
OUTPUT_DIR = BASE / f"received_data: {time.asctime()}"
CSV_OUTPUT_FILE = BASE / f"wyniki_symulacji: {time.asctime()}.csv"

# Adresy IPv4 przypisywane nadajnikowi i odbiornikowi
TRANSMITTER_IP = "192.168.1.1"
RECEIVER_IP = "192.168.1.2"

# Wszystkie tryby ARQ porównywane w symulacji
ARQ_MODES = ["stop_and_wait", "go_back_n", "selective_repeat"]
WINDOW_SIZE = 4
MAX_ATTEMPTS = 11

# Kanał: "GILBERT_ELLIOTT" lub "BSC"
CHANNEL_MODEL = "GILBERT_ELLIOTT"

CRC_WIDTH = 8
USE_RANDOM_CRC = False  # False -> dla width=32 użyje CRC32

CHUNK_SIZE = 32

p_good_list = [0.0001, 0.0005]
p_bad_list = [0.01, 0.05]
p_gb_list = [0.0, 0.005]
p_bg = 0.05


def generate_random_crc(width: int) -> CRC:
    if width < 1:
        raise ValueError("Szerokość CRC musi być >= 1")
    middle_bits = random.getrandbits(max(0, width - 1)) << 1
    polynomial = (1 << width) | middle_bits | 1
    return CRC(width, polynomial)


def build_detector():
    if not USE_RANDOM_CRC and CRC_WIDTH == 32:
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


def format_run_filename(
    mode: str, combo_idx: int, run_idx: int, p_g: float, p_b: float, p_g2b: float
) -> Path:
    """Tworzy unikalny plik .txt dla każdego runa, kombinacji i trybu ARQ."""
    run_dir = OUTPUT_DIR / mode / f"combo_{combo_idx:03d}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir / (
        f"run_{run_idx:03d}_{mode}_combo_{combo_idx:03d}_"
        f"pg={p_g}_pb={p_b}_pgb={p_g2b}_pbg={p_bg}.txt"
    )


def run_simulation(runs: int = 20, show_plots: bool = True):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    detector = build_detector()
    print(
        f"Start | TX IP={TRANSMITTER_IP} -> RX IP={RECEIVER_IP} | "
        f"Tryby: {', '.join(ARQ_MODES)} | Kanał: {CHANNEL_MODEL} | "
        f"CRC-{detector.width} ({hex(detector.polynomial)}) | okno={WINDOW_SIZE}"
    )

    param_table = list(itertools.product(p_good_list, p_bad_list, p_gb_list))
    total_combos = len(param_table)
    labels = [
        f"#{idx} pg={pg} pb={pb} pgb={pgb}"
        for idx, (pg, pb, pgb) in enumerate(param_table, start=1)
    ]

    csv_rows = []
    series = {
        mode: {
            "success_rate": [],
            "mean_retx": [],
            "mean_failed": [],
            "mean_bad_rx": [],
            "mean_dup_rx": [],
        }
        for mode in ARQ_MODES
    }

    for mode in ARQ_MODES:
        for combo_idx, (p_g, p_b, p_g2b) in enumerate(param_table, start=1):
            print(
                f"Wykonuję combo #{combo_idx:03d}/{total_combos} | tryb={mode} | "
                f"p_good={p_g}, p_bad={p_b}, p_gb={p_g2b}, p_bg={p_bg} (runs={runs})..."
            )

            retx_runs = []
            failed_runs = []
            bad_rx_runs = []
            dup_rx_runs = []
            all_ok_runs = 0

            for run_idx in range(1, runs + 1):
                run_file = format_run_filename(mode, combo_idx, run_idx, p_g, p_b, p_g2b)

                receiver = Receiver(
                    detector=detector,
                    ip=RECEIVER_IP,
                    sender_ip=TRANSMITTER_IP,
                    mode=mode,
                    window_size=WINDOW_SIZE,
                    output_file=run_file,
                )
                channel = build_channel(p_g, p_b, p_g2b)
                transmitter = Transmitter(
                    ip=TRANSMITTER_IP,
                    dst_ip=RECEIVER_IP,
                    chunk_size=CHUNK_SIZE,
                    mode=mode,
                    channel=channel,
                    receiver=receiver,
                    detector=detector,
                    window_size=WINDOW_SIZE,
                    max_attempts=MAX_ATTEMPTS,
                    verbose=False,
                )

                ok = transmitter.send_file(FILE_NAME)
                receiver.save_file(run_file)

                if ok and receiver.finished:
                    all_ok_runs += 1

                retx_runs.append(transmitter.mean_retransmissions())
                failed_runs.append(transmitter.failed_frames)
                bad_rx_runs.append(receiver.mean_bad_frames())
                dup_rx_runs.append(receiver.duplicate_frames)

            success_rate = all_ok_runs / runs
            mean_retx = float(np.mean(retx_runs))
            mean_failed = float(np.mean(failed_runs))
            mean_bad_rx = float(np.mean(bad_rx_runs))
            mean_dup_rx = float(np.mean(dup_rx_runs))

            series[mode]["success_rate"].append(success_rate)
            series[mode]["mean_retx"].append(mean_retx)
            series[mode]["mean_failed"].append(mean_failed)
            series[mode]["mean_bad_rx"].append(mean_bad_rx)
            series[mode]["mean_dup_rx"].append(mean_dup_rx)

            csv_rows.append({
                "combo_id": combo_idx,
                "mode": mode,
                "transmitter_ip": TRANSMITTER_IP,
                "receiver_ip": RECEIVER_IP,
                "runs": runs,
                "window_size": WINDOW_SIZE,
                "output_dir": str(OUTPUT_DIR / mode / f"combo_{combo_idx:03d}"),
                "channel_model": CHANNEL_MODEL,
                "crc_width": detector.width,
                "crc_polynomial_hex": hex(detector.polynomial),
                "p_good": p_g,
                "p_bad": p_b,
                "p_gb": p_g2b,
                "p_bg": p_bg,
                "success_rate": round(success_rate, 6),
                "mean_retransmissions": round(mean_retx, 6),
                "mean_failed_frames": round(mean_failed, 6),
                "mean_bad_rx_ratio": round(mean_bad_rx, 6),
                "mean_duplicate_rx": round(mean_dup_rx, 6),
            })

            print(
                f"  -> Wynik [{mode}] #{combo_idx:03d}: ok={all_ok_runs}/{runs} | "
                f"śr. retx={mean_retx:.3f} | nieudane={mean_failed:.3f} | "
                f"złe RX={mean_bad_rx:.3f} | duplikaty={mean_dup_rx:.1f}"
            )

    with open(CSV_OUTPUT_FILE, mode="w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"Zapisano wyniki CSV do: {CSV_OUTPUT_FILE}")

    if show_plots:
        x = np.arange(len(labels))
        fig, axes = plt.subplots(5, 1, figsize=(max(12, len(labels) * 1.4), 16), sharex=True)

        metrics = [
            ("success_rate", "Skuteczność (0..1)", "o"),
            ("mean_retx", "Śr. retransmisji", "s"),
            ("mean_failed", "Śr. nieudanych", "^"),
            ("mean_bad_rx", "Śr. złych RX", "d"),
            ("mean_dup_rx", "Śr. duplikatów RX", "x"),
        ]

        axes[0].set_title(
            f"Porównanie trybów ARQ ({', '.join(ARQ_MODES)}) | "
            f"{CHANNEL_MODEL} | CRC-{detector.width} | {TRANSMITTER_IP} -> {RECEIVER_IP}"
        )

        for ax, (key, ylabel, marker) in zip(axes, metrics):
            for mode in ARQ_MODES:
                ax.plot(x, series[mode][key], marker=marker, label=mode)
            ax.set_ylabel(ylabel)
            ax.grid(True)
            ax.legend()

        axes[-1].set_xticks(x)
        axes[-1].set_xticklabels(labels, rotation=35, ha="right")

        fig.subplots_adjust(bottom=0.14)
        plt.tight_layout()
        plt.show()


if __name__ == "__main__":
    run_simulation(runs=20, show_plots=True)
