from io import BytesIO

from openpyxl import load_workbook

from app.modules.xlsx_export import xlsx_response
from app.routes import _csv_response


def test_csv_export_escapes_formula_like_values():
    response = _csv_response(
        "safe.csv",
        ["Имя"],
        [["=1+1"], ["  @SUM(A1:A2)"], ["обычный текст"]],
    )
    text = response.get_data(as_text=True)
    assert "'=1+1" in text
    assert "'  @SUM(A1:A2)" in text
    assert "обычный текст" in text


def test_xlsx_export_stores_formula_like_values_as_text():
    response = xlsx_response("safe.xlsx", "Данные", ["Значение"], [["=1+1"]])
    workbook = load_workbook(BytesIO(response.get_data()), data_only=False)
    cell = workbook.active["A2"]
    assert cell.value == "=1+1"
    assert cell.data_type == "s"
