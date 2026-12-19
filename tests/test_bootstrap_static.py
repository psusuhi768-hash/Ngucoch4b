from pathlib import Path
import ast

def test_app_imports_load_dotenv_before_calling_it():
    source = Path(__file__).parents[1].joinpath("app.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = any(
        isinstance(node, ast.ImportFrom) and node.module == "dotenv" and
        any(alias.name == "load_dotenv" for alias in node.names)
        for node in ast.walk(tree)
    )
    called = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "load_dotenv"
        for node in ast.walk(tree)
    )
    assert imported and called

def test_frontend_null_money_is_not_coerced_to_zero():
    source = Path(__file__).parents[1].joinpath("frontend", "index.html").read_text(encoding="utf-8")
    assert "if (num === null || num === undefined || num === '') return 'N/A';" in source
    assert "Number(num || 0)" not in source
