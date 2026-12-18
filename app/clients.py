"""Operations for registering and viewing clients."""


def validate_client_data(full_name, phone):
    if not full_name or not full_name.strip():
        raise ValueError("Укажите ФИО клиента.")
    if not phone or not phone.strip():
        raise ValueError("Укажите телефон клиента.")
