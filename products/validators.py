"""
Валидаторы штрихкодов.

Поддерживаются форматы EAN-13, EAN-8, UPC-A, UPC-E.
Штрихкод хранится как строка, чтобы не потерять ведущие нули.
Проверяется длина, допустимые символы и контрольная цифра.
"""

from __future__ import annotations


class BarcodeError(ValueError):
    """Ошибка валидации штрихкода."""

    def __init__(self, message: str, code: str = "invalid_barcode"):
        super().__init__(message)
        self.message = message
        self.code = code


def _check_digit_ean(digits: str) -> int:
    """
    Вычисляет контрольную цифру для EAN-13 / EAN-8 / UPC-A.

    Алгоритм: суммируем цифры, начиная справа (перед контрольной),
    с чередующимися весами 3 и 1, затем берём дополнение до 10.
    """
    body = digits[:-1]
    total = 0
    # Идём справа налево, вес первой справа цифры = 3
    for index, char in enumerate(reversed(body)):
        weight = 3 if index % 2 == 0 else 1
        total += int(char) * weight
    return (10 - (total % 10)) % 10


def _upce_to_upca(upce: str) -> str:
    """
    Преобразует 8-значный UPC-E в 12-значный UPC-A.

    Используется таблица развёртывания в зависимости от последней цифры
    (перед контрольной) — шестой цифры кода.
    """
    # upce: [0] number system, [1..6] manufacturer/product, [7] check digit
    number_system = upce[0]
    body = upce[1:7]
    check = upce[7]
    last = body[5]  # шестая цифра тела

    if last in "012":
        manufacturer = body[0:2] + last + "00"
        product = "00" + body[2:5]
    elif last == "3":
        manufacturer = body[0:3] + "00"
        product = "000" + body[3:5]
    elif last == "4":
        manufacturer = body[0:4] + "0"
        product = "0000" + body[4]
    elif last in "56789":
        manufacturer = body[0:5]
        product = "0000" + last
    else:  # pragma: no cover - недостижимо
        manufacturer = body[0:5]
        product = "0000" + last

    return number_system + manufacturer + product + check


def validate_barcode(raw: str) -> str:
    """
    Проверяет и нормализует штрихкод.

    Возвращает очищенную строку цифр. При ошибке бросает BarcodeError
    с понятным русскоязычным сообщением.
    """
    if raw is None:
        raise BarcodeError("Штрихкод не указан.")

    barcode = str(raw).strip().replace(" ", "").replace("-", "")

    if not barcode:
        raise BarcodeError("Введите штрихкод.")

    if not barcode.isdigit():
        raise BarcodeError("Штрихкод должен содержать только цифры.")

    length = len(barcode)

    if length == 13:
        # EAN-13
        if _check_digit_ean(barcode) != int(barcode[-1]):
            raise BarcodeError("Неверная контрольная цифра штрихкода (EAN-13).")
        return barcode

    if length == 12:
        # UPC-A — контрольная цифра проверяется так же, как у EAN-13
        if _check_digit_ean(barcode) != int(barcode[-1]):
            raise BarcodeError("Неверная контрольная цифра штрихкода (UPC-A).")
        return barcode

    if length == 8:
        # EAN-8 либо UPC-E (оба 8 цифр). Различаем по валидности контрольной цифры.
        # Сначала пробуем как EAN-8.
        if _check_digit_ean(barcode) == int(barcode[-1]):
            return barcode
        # Затем пробуем как UPC-E (нулевой первый символ, система 0 или 1)
        if barcode[0] in "01":
            try:
                upca = _upce_to_upca(barcode)
                if _check_digit_ean(upca) == int(upca[-1]):
                    return barcode
            except (IndexError, ValueError):
                pass
        raise BarcodeError("Неверная контрольная цифра штрихкода (EAN-8/UPC-E).")

    raise BarcodeError(
        "Недопустимая длина штрихкода. Поддерживаются EAN-13, EAN-8, UPC-A, UPC-E."
    )
