def calculate_division(data: int, divider: int) -> int:
    """Dzielenie wielomianowe modulo-2 (XOR) w GF(2)."""
    if divider == 0:
        raise ValueError("Dzielnik CRC nie może wynosić 0")
    data_len = data.bit_length()
    div_len = divider.bit_length()
    for i in range(data_len - div_len, -1, -1):
        if (data >> (div_len - 1 + i)) & 1:
            data ^= divider << i
    return data
