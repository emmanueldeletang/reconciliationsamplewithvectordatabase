import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from recon.config import Settings  # noqa: E402
from recon.service import ReconService  # noqa: E402


@pytest.fixture
def svc():
    s = Settings()
    s.data_backend = "memory"
    s.embeddings = "hashing"
    s.docintel_mode = "simulated"
    s.azure_openai_endpoint = ""
    s.initial_invoices = 15
    service = ReconService(s)
    service.reset_demo()
    return service
