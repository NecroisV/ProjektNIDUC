
from pathlib import Path

from channels.bsc import Bsc
from channels.gilbert_elliott import GilbertElliott

from receiever import Receiver
from transmiter import Transmitter

from arq.stop_and_wait import StopAndWait
from arq.go_back_n import GoBackN, GoBackNReceiver
from arq.selective_repeat import SelectiveRepeat, SelectiveRepeatReceiver

from errror_detection.crc import CRC, CRC32


BASE = Path(__file__).resolve().parent

FILE_NAME = BASE / "test.txt"

CHUNK_SIZE = 32
ERROR_CHANCE = 0.001
WINDOW_SIZE = 4
MAX_ATTEMPTS = 100


def run_test(
    detector,
    channel,
    name,
    output_name,
    protocol_class=StopAndWait,
    receiver_class=Receiver
):

    print("\n-------------", name, "-------------")

    transmitter = Transmitter(
        address=1,
        chunk_size=CHUNK_SIZE
    )

    receiver = receiver_class(
        address=2,
        sender_address=1
    )

    if protocol_class == StopAndWait:

        protocol = protocol_class(
            transmitter=transmitter,
            receiver=receiver,
            channel=channel,
            detector=detector,
            max_attempts=MAX_ATTEMPTS,
            verbose=False
        )

    else:

        if isinstance(receiver, SelectiveRepeatReceiver):
            receiver.window_size = WINDOW_SIZE

        protocol = protocol_class(
            transmitter=transmitter,
            receiver=receiver,
            channel=channel,
            detector=detector,
            window_size=WINDOW_SIZE,
            max_attempts=MAX_ATTEMPTS,
            verbose=False
        )

    result = protocol.send_file(FILE_NAME)

    print("Sukces transmisji:", result)
    print("Liczba prób:", protocol.attempts)
    print("Retransmisje:", protocol.retransmissions)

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

    protocols = [
        ("Stop-and-Wait", StopAndWait, Receiver),
        ("Go-Back-N", GoBackN, GoBackNReceiver),
        ("Selective Repeat", SelectiveRepeat, SelectiveRepeatReceiver)
    ]

    detectors = [
        ("CRC-4", CRC(4, 0b10011)),
        ("CRC-32", CRC32())
    ]

    for protocol_name, protocol_class, receiver_class in protocols:

        for crc_name, detector in detectors:

            run_test(
                detector,
                Bsc(error_chance=ERROR_CHANCE),
                f"{protocol_name} + BSC + {crc_name}",
                BASE / f"received_{protocol_class.__name__}_bsc_{crc_name}.txt",
                protocol_class,
                receiver_class
            )

            run_test(
                detector,
                GilbertElliott(
                    error_good=0.0001,
                    error_bad=0.1,
                    p=0.001,
                    r=0.1
                ),
                f"{protocol_name} + Gilbert-Elliott + {crc_name}",
                BASE / f"received_{protocol_class.__name__}_ge_{crc_name}.txt",
                protocol_class,
                receiver_class
            )
