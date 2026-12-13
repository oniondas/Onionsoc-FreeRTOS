#!/usr/bin/env python3
"""Build the firmware images and run the FreeRTOS tests on the full OnionSoC RTL.
Usage: python3 tb/run.py [test ...]      tests: rtosbench rtosbench_rel rtosdemo (default: all)
Logs and raw results: tb/logs/. About 9 minutes for all three."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
#        name            cocotb module     firmware          make target  image
ALL = [("rtosbench",     "test_rtosbench", "apps/rtosbench", "all",       "build/rtosbench.hex"),
       ("rtosbench_rel", "test_rtosbench", "apps/rtosbench", "release",   "build-rel/rtosbench.hex"),
       ("rtosdemo",      "test_rtosdemo",  "apps/rtosdemo",  "all",       "build/rtosdemo.hex")]
TESTS = [t for t in ALL if len(sys.argv) < 2 or t[0] in sys.argv[1:]]
os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
subprocess.run(["make", "-s", "-C", os.path.join(TOP, "soc/sw/bootrom")], check=True)
ok = True
for name, mod, fw, target, hexf in TESTS:
    subprocess.run(["make", "-s", "-C", os.path.join(TOP, fw), target], check=True, stdout=subprocess.DEVNULL)
    hexp = os.path.join(TOP, fw, hexf)
    logf = os.path.join(HERE, "logs", name + ".log")
    env = dict(os.environ, RESULTS_NAME=name)
    with open(logf, "w") as log:
        p = subprocess.run(["make", "-s", f"MODULE={mod}", f"PLUSARGS=+sram={hexp}",
                            f"COCOTB_RESULTS_FILE=logs/{name}.xml"], cwd=HERE, stdout=log, stderr=subprocess.STDOUT, env=env)
    txt = open(logf, encoding="utf-8", errors="replace").read()
    good = p.returncode == 0 and "FAIL=0" in txt
    summary = [l.split("INFO", 1)[-1].strip() for l in txt.splitlines() if "firmware:" in l]
    print(f"{name:14s} {'PASS' if good else 'FAIL'}  {summary[-1] if summary else ''}")
    ok &= good
sys.exit(0 if ok else 1)
