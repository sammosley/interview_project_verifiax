import os
import pytest

_PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))

# Look for the PDF in private_local/ first, then the project root.
_CANDIDATES = [
    os.path.join(_PROJECT_ROOT, "private_local", "Problem_Description_Software_Coding.pdf"),
    os.path.join(_PROJECT_ROOT, "Problem_Description_Software_Coding.pdf"),
]

PDF_PATH = next((p for p in _CANDIDATES if os.path.exists(p)), None)


@pytest.fixture(scope="session")
def pdf_path():
    if PDF_PATH is None:
        pytest.skip("Problem_Description_Software_Coding.pdf not found (place in private_local/ or project root)")
    return PDF_PATH


def pytest_collection_modifyitems(config, items):
    """Auto-skip any test that uses PDF_PATH directly (module-level constant) when file is absent."""
    pass
