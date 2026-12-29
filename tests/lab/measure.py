"""Measures the time and memory of the lab. Usage: python tests/lab/measure.py"""
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from helpers import case, variant
from test_robust import pusher

from redkit import lab, robust

# Peak memory of the game servers, read every second until the script stops.
MEMORY_PROBE = """
$peak = 0
while ($true) {
  Get-CimInstance Win32_Process -Filter "Name='java.exe'" |
    Where-Object { $_.CommandLine -match 'redstone\\.job' } |
    ForEach-Object { if ($_.WorkingSetSize -gt $peak) { $peak = $_.WorkingSetSize; [Console]::WriteLine($peak) } }
  Start-Sleep -Seconds 1
}
"""


def timed(cases: list[dict], trace: bool = False) -> float:
    with tempfile.TemporaryDirectory() as tmp:
        begin = time.monotonic()
        result = lab.run_cases(cases, Path(tmp), trace=trace)
        elapsed = time.monotonic() - begin
    failed = [c for c in result["cases"] if not c["ok"]]
    if failed:
        raise SystemExit(f"worthless measurement, failing cases: {failed[:3]}")
    return elapsed


def main() -> None:
    one = [case("lever-lamp")]
    fifty = [variant("lever-lamp", f"case-{i}") for i in range(50)]
    probe = subprocess.Popen(["powershell", "-NoProfile", "-Command", MEMORY_PROBE],
                             stdout=subprocess.PIPE, text=True)
    try:
        subprocess.run([str(lab.LAB_DIR / "gradlew.bat"), "--stop"], cwd=lab.LAB_DIR,
                       check=True, stdout=subprocess.DEVNULL)
        rows = [("1 case, Gradle stopped", timed(one))]
        warm = [timed(one) for _ in range(3)]
        rows.append((f"1 case, warm Gradle (median of {', '.join(f'{w:.1f}' for w in warm)})",
                     statistics.median(warm)))
        full = robust.variants(pusher(), spam={"port": "lever", "do": "pull", "wait": 40})
        rows.append((f"full robustness, {len(full)} variants", timed(full)))
        rows.append(("50 cases", timed(fifty)))
    finally:
        probe.kill()
    peaks = [int(line) for line in probe.stdout.read().split()]

    print("| Measurement | Result |\n|---|---|")
    for name, seconds in rows:
        print(f"| {name} | {seconds:.1f} s |")
    print(f"| Peak memory of the server | {max(peaks, default=0) / 1024**2:.0f} MB |")


if __name__ == "__main__":
    main()
