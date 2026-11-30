"""Маскирование адреса для журнала доставки: Delivery хранит адрес только в маскированном виде (AGENTS 4, п. 23)."""

VISIBLE_TAIL = 3
MASK = "***"


def mask_address(address: str) -> str:
    """Email — первые две буквы имени и домен; телефон и ID мессенджера — последние три символа.

    По маске оператор может отличить «не тот адрес» от «адрес есть, канал лежит», не видя контакт целиком.
    """
    if "@" in address:
        name, _, domain = address.partition("@")
        return f"{name[:2]}{MASK}@{domain}"
    if len(address) <= VISIBLE_TAIL:
        return MASK
    return f"{MASK}{address[-VISIBLE_TAIL:]}"
