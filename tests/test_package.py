import skillctl


def test_package_exposes_version() -> None:
    assert skillctl.__version__ == "0.1.0"
