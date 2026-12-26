import metrason


def test_package_imports_and_has_version() -> None:
    assert metrason.__version__ == "0.1.0"
