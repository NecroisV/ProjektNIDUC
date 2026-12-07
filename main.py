from pathlib import Path
from chanel import Channel
from receiever import Receiver
from transmiter import Transmitter
from arq.stop_and_wait import StopAndWait
from errror_detection.crc import CRC, CRC32


BASE = Path(__file__).resolve().parent

FILE_NAME = BASE / "test.txt"
CHUNK_SIZE = 32
ERROR_CHANCE = 0


def run_test(detector, name, output_name):

    print("\n-------------", name, "-------------")

    transmitter = Transmitter(
        address=1,
        chunk_size=CHUNK_SIZE
    )

    receiver = Receiver(
        address=2,
        sender_address=1
    )

    channel = Channel(
        error_chance=ERROR_CHANCE
    )

    stop_and_wait = StopAndWait(
        transmitter=transmitter,
        receiver=receiver,
        channel=channel,
        detector=detector,
        max_attempts=100,
        verbose=False
    )

    result = stop_and_wait.send_file(FILE_NAME)

    print("Sukces transmisji:", result)
    print("Liczba prób:", stop_and_wait.attempts)
    print("Retransmisje:", stop_and_wait.retransmissions)

    if not result:
        print("Transmisja nie powiodła się")
        return

    receiver.save_file(output_name)

    original = FILE_NAME.read_bytes()
    received = output_name.read_bytes()

    print("Wysłane bajty:", len(original))
    print("Odebrane bajty:", len(received))
    print("Pliki identyczne:", original == received)


if __name__ == "__main__":

    crc4 = CRC(4, 0b10011)
    crc32 = CRC32()

    run_test(
        crc4,
        "CRC-4",
        BASE / "received_crc4.txt"
    )

    run_test(
        crc32,
        "CRC-32",
        BASE / "received_crc32.txt"
    )
