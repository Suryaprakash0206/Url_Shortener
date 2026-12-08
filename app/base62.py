ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

def encode_base62(number: int) -> str:
    if number < 0:
        raise ValueError("The ID must be zero or greater.")

    if number == 0:
        return "0"

    digits = []
    while number > 0:
        number, remainder = divmod(number, 62)
        digits.append(ALPHABET[remainder])

    return "".join(reversed(digits))