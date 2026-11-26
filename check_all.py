"""Run the original regression and this round's blind-hint joint check, propagating failure."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CHECKS = ('check_project.py', 'check_blind.py')


def main():
    failed = []
    for script in CHECKS:
        print(f'--- {script} ---', flush=True)
        completed = subprocess.run([sys.executable, '-B', str(ROOT / script)], cwd=ROOT)
        if completed.returncode != 0:
            failed.append(script)
    print(f'VERIFY SUMMARY checks={len(CHECKS)} failed={",".join(failed) if failed else "none"} '
          f'result={"FAIL" if failed else "PASS"}')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
