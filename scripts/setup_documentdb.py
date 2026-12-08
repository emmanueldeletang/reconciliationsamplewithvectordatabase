"""Create the indexes on an Azure DocumentDB cluster and load the demo data.

    export DATA_BACKEND=documentdb
    export DOCUMENTDB_URI="mongodb+srv://<user>:<password>@<cluster>.mongocluster.cosmos.azure.com/?tls=true&authMechanism=SCRAM-SHA-256&retrywrites=false&maxIdleTimeMS=120000"
    python scripts/setup_documentdb.py            # indexes + 500 products + 40 invoices in the inbox
    python scripts/setup_documentdb.py --check    # run one hybrid query and print the plan

Full-text (BM25) search is in preview on Azure DocumentDB: enable it in the portal
(Settings > Features > Full-text search) and wait about 10 minutes before running this
script, or set FTS_MODE=text to use a classic $text index instead.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from recon.config import Settings  # noqa: E402
from recon.service import ReconService  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    s = Settings()
    if s.data_backend != "documentdb":
        print("Set DATA_BACKEND=documentdb and DOCUMENTDB_URI first.")
        return 2
    svc = ReconService(s)
    if a.check:
        res = svc.playground("EVOO casa verdeli 6x1l", "SUP-ATL", top=5)
        print(json.dumps({"fused": res["fused"], "reranked": [(c["product_id"], c["score"]) for c in res["reranked"]]}, indent=2))
        return 0
    r = svc.reset_demo()
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
