from src.baseline import project_banner


def test_project_banner() -> None:
    assert "MovieLens" in project_banner()
