import datetime
import subprocess
import sys
from pathlib import Path

LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

STEPS = [
    ("INGEST", [sys.executable, "pipeline/ingest.py"]),
    ("VALIDATE", [sys.executable, "pipeline/validate.py"]),
    ("LOAD_PUBLIC_PRICES", [sys.executable, "pipeline/load_public_prices.py"]),
    (
        "BUILD_SQL",
        [
            sys.executable,
            "-c",
            "import duckdb, pathlib; "
            "con = duckdb.connect('data/clean/harvestiq.duckdb'); "
            "[con.execute(f.read_text()) for f in sorted(pathlib.Path('sql').glob('*.sql'))]; "
            "con.close()",
        ],
    ),
    ("BUILD_METRICS", [sys.executable, "-m", "metrics.build_metrics"]),
    ("TESTS", [sys.executable, "-m", "pytest", "tests/", "-v"]),
]


def main() -> None:
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = LOG_DIR / f"run_{ts}.log"

    with log_path.open("w", encoding="utf-8") as log_file:
        header = f"=== HarvestIQ Release 1.0 Run Started: {ts} ===\n"
        print(header, end="")
        log_file.write(header)

        for name, cmd in STEPS:
            banner = f"\n--- STEP: {name} ---\n"
            print(banner, end="")
            log_file.write(banner)
            log_file.flush()

            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            print(result.stdout, end="")
            log_file.write(result.stdout)
            log_file.flush()

            if result.returncode != 0:
                fail_msg = (
                    f"\n[FAILED] Step {name} exited with code {result.returncode}. "
                    f"Log: {log_path}\n"
                )
                print(fail_msg, file=sys.stderr)
                log_file.write(fail_msg)
                sys.exit(result.returncode)

        footer = f"\n=== Run COMPLETED successfully. Log saved to: {log_path} ===\n"
        print(footer, end="")
        log_file.write(footer)


if __name__ == "__main__":
    main()