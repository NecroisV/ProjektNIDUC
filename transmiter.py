
class Transmitter:
    def __init__(self, address, chunk_size):

        if not 2 <= chunk_size <= 256:
            raise ValueError("Rozmiar fragmentu musi wynosić 2-256 bajtów")

        self.address = address
        self.chunk_size = chunk_size

    def start_transmitting(self, file_name):

        with open(file_name, "rb") as file:

            while True:

                chunk = file.read(self.chunk_size)

                if not chunk:
                    break

                yield chunk
