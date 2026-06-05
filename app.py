"""Application entrypoint for packaging."""
from __future__ import annotations

import argparse
import json
import sys

from main import run_app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--smoke-test", action="store_true", help="run offline packaged-app smoke test")
    parser.add_argument("--smoke-output", default="", help="directory for smoke-test outputs")
    parser.add_argument("--clinical-batch-test", action="store_true", help="run 10-scenario offline clinical acceptance test")
    parser.add_argument("--clinical-batch-output", default="", help="directory for clinical batch outputs")
    parser.add_argument("--quick-paste-batch-test", action="store_true", help="run 50-scenario quick-paste acceptance test")
    parser.add_argument("--quick-paste-output", default="", help="directory for quick-paste batch outputs")
    parser.add_argument("--order-batch-test", action="store_true", help="run 50-scenario order-paste acceptance test")
    parser.add_argument("--order-output", default="", help="directory for order batch outputs")
    args = parser.parse_args()
    if args.smoke_test:
        from core.offline_smoke import run_offline_smoke

        result = run_offline_smoke(args.smoke_output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result.get("success") else 1)
    if args.clinical_batch_test:
        from core.clinical_batch import run_clinical_batch

        result = run_clinical_batch(args.clinical_batch_output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result.get("success") else 1)
    if args.quick_paste_batch_test:
        from core.quick_paste_batch import run_quick_paste_batch

        result = run_quick_paste_batch(args.quick_paste_output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result.get("success") else 1)
    if args.order_batch_test:
        from core.order_batch import run_order_batch

        result = run_order_batch(args.order_output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result.get("success") else 1)
    run_app()
