import tools


def test_calculate_multiply():
    assert tools.calculate.__wrapped__(3, 7, "multiply") == "21"


def test_calculate_division_by_zero():
    assert tools.calculate.__wrapped__(10, 0, "divide") == "Error: division by zero."


def test_search_products_finds_monitors(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DB_PATH", tmp_path / "products.db")
    result = tools.search_products.__wrapped__("monitor")

    assert "Monitor Office 24" in result
    assert "Monitor Design 27" in result


def test_list_only_in_stock_excludes_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DB_PATH", tmp_path / "products.db")
    result = tools.list_products.__wrapped__(True)

    assert "Notebook Study 14" in result
    assert "Notebook Travel 13" not in result
    assert "USB-C Hub" not in result
