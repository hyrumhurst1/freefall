"""Inspect local capacity or compare saved pointing runs. No network or model calls."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time

GIB = 1024 ** 3
ROOT = Path(__file__).resolve().parents[1]


def _read(binary, *args):
    """Fixed system executables only. Never use the shell, PATH or probe output as a command."""
    try:
        result = subprocess.run(
            [binary, *args], timeout=3, check=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="ascii",
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _windows():
    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                    ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                    ("other", ctypes.c_uint64 * 5)]

    kernel = ctypes.windll.kernel32
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    total = available = None
    if kernel.GlobalMemoryStatusEx(ctypes.byref(status)):
        total, available = status.total, status.available

    def sample():
        ticks = [ctypes.c_uint64() for _ in range(3)]
        if kernel.GetSystemTimes(*(ctypes.byref(t) for t in ticks)):
            return [t.value for t in ticks]

    before = sample()
    time.sleep(.15)
    after = sample()
    busy = None
    if before and after:
        idle, system, user = [end - start for start, end in zip(before, after)]
        # Kernel time includes idle time on Windows.
        if 0 <= idle <= system + user and system + user:
            busy = round(100 * (1 - idle / (system + user)))
    return total, available, busy


def _mac():
    def sysctl(key):
        return _read("/usr/sbin/sysctl", "-n", key)

    unified = platform.machine().lower() == "arm64" or sysctl("hw.optional.arm64") == "1"
    size = sysctl("hw.memsize")
    total = int(size) if size.isdecimal() else None
    pressure = {"1": "normal", "2": "warning", "4": "critical"}.get(
        sysctl("kern.memorystatus_vm_pressure_level"))
    pages = _read("/usr/bin/vm_stat")
    page_size = re.search(r"page size of (\d+) bytes", pages)
    free = re.search(r"Pages free:\s+(\d+)", pages)
    inactive = re.search(r"Pages inactive:\s+(\d+)", pages)
    available = None
    if page_size and free and inactive:
        # Inactive pages are only potentially reclaimable. Speculative pages are already free.
        available = int(page_size[1]) * (int(free[1]) + int(inactive[1]))
        if total and available > total:
            available = None
    return total, available, unified, pressure


def _linux():
    try:
        data = Path("/proc/meminfo").read_text(encoding="ascii")
    except OSError:
        return None, None
    fields = {key: int(kib) * 1024 for key, kib in re.findall(
        r"^(MemTotal|MemAvailable):\s+(\d+) kB", data, re.M)}
    return fields.get("MemTotal"), fields.get("MemAvailable")


def _nvidia():
    if sys.platform == "win32":
        directory = ctypes.create_unicode_buffer(1024)
        if not 0 < ctypes.windll.kernel32.GetSystemDirectoryW(directory, len(directory)) < len(directory):
            return None
        binary = str(Path(directory.value) / "nvidia-smi.exe")
    elif sys.platform.startswith("linux"):
        binary = "/usr/bin/nvidia-smi"
    else:
        return None
    raw = _read(binary, "--query-gpu=memory.total,memory.free,utilization.gpu",
                "--format=csv,noheader,nounits")
    devices = []
    for row in raw.splitlines():
        parts = [item.strip() for item in row.split(",")]
        if len(parts) != 3 or not all(n.isdecimal() for n in parts[:2]):
            continue
        total, free = map(int, parts[:2])
        if not total or free > total:
            continue
        busy = int(parts[2]) if parts[2].isdecimal() and int(parts[2]) <= 100 else None
        devices.append(dict(total_gib=round(total / 1024, 3), free_gib=round(free / 1024, 3),
                            utilization_pct=busy))
    # Do not add the VRAM of different cards or count RAM as additional VRAM.
    return max(devices, key=lambda device: device["free_gib"], default=None)


def _gib(value):
    return round(value / GIB, 2) if value is not None else None


def report():
    """Return aggregate readings only. Never include usernames, paths, process lists or keys."""
    total = available = pressure = busy = load = None
    unified = False
    if sys.platform == "win32":
        total, available, busy = _windows()
    elif sys.platform == "darwin":
        total, available, unified, pressure = _mac()
    elif sys.platform.startswith("linux"):
        total, available = _linux()
    if hasattr(os, "getloadavg") and os.cpu_count():
        try:
            load = round(os.getloadavg()[0] / os.cpu_count(), 2)
        except OSError:
            pass
    try:
        disk = _gib(shutil.disk_usage(ROOT).free)
    except OSError:
        disk = None
    result = dict(platform=platform.system(), memory=dict(
        total_gib=_gib(total), available_gib=_gib(available), unified=unified,
        estimated=sys.platform == "darwin", pressure=pressure),
        gpu=None if unified else _nvidia(), cpu_busy_pct=busy, load_per_cpu=load,
        disk_free_gib=disk, warnings=[])
    result["recommendation"] = _recommend(result)
    return result


def _recommend(info):
    memory, gpu, disk = info["memory"], info["gpu"], info["disk_free_gib"]
    free = memory["available_gib"]
    warnings = info["warnings"]
    windows = info["platform"] == "Windows"
    mac = info["platform"] == "Darwin"
    if not windows and not mac:
        warnings.append("Native editor actions require Windows or macOS. Use /practice or the pointing benchmark.")
    if (info["cpu_busy_pct"] or 0) >= 85 or (info["load_per_cpu"] or 0) >= 1:
        warnings.append("High CPU load. Repeat the benchmark at idle and with your usual apps running.")
    if gpu and (gpu["utilization_pct"] or 0) >= 85:
        warnings.append("GPU is busy. Wait for an idle sample before comparing timings.")
    if disk is None:
        warnings.append("Check free space on the model drive before downloading.")
    elif disk < 9:
        warnings.append("Project drive space is tight. Verify space on the model drive first.")
    low_ram = (memory["pressure"] in ("warning", "critical")
               or free is not None and free < max(2, (memory["total_gib"] or 0) * .08))
    if low_ram:
        warnings.append("Memory pressure is high. Free memory and rerun before loading new weights.")
    if free is None:
        warnings.append("Available system memory is unknown. Check headroom before loading a model.")

    prefix = ("Start with Direct for offline Windows actions. " if windows else
              "Start with Direct in a Mac scratchpad after Mac setup. " if mac else
              "Start with the scripted playground. ")
    if memory["unified"]:
        # Reserve extra capacity for the OS and display on a shared pool.
        budget = max(0, (free or 0) - 4)
        runtime = "a compatible Metal build of llama.cpp"
    elif gpu:
        budget = gpu["free_gib"]
        runtime = "a compatible CUDA build of llama.cpp"
    else:
        budget = 0
        runtime = ""
        warnings.append("No dedicated NVIDIA reading. Other accelerators or CPU inference may still work.")
    if low_ram or budget < 8:
        return prefix + ("Cloud can supply AI with approval and possible charges. Hybrid still needs local vision."
                         if windows or mac else "Try local pointing only with a compatible server and verified headroom.")
    quant = "Q6_K" if budget >= 12 else "Q4_K_M"
    advice = f"Test NorthCUA Nano 9B {quant} with the F16 projector on {runtime}. "
    if budget >= 24:
        advice += ("If supported and the full weights fit, compare Mini 35B (3B active) on the same fixture. ")
    if windows or mac:
        advice += "Hybrid keeps pointing local and sends planning to OpenRouter with approval."
    return prefix + advice.strip()


def summary(data):
    def show(number, unit=" GiB"):
        return f"{number}{unit}" if number is not None else "unknown"

    ram, gpu = data["memory"], data["gpu"]
    label = "Unified memory" if ram["unified"] else "RAM"
    kind = "estimated available" if ram["estimated"] else "available"
    yield f"{label}: {show(ram['available_gib'])} {kind} of {show(ram['total_gib'])}."
    if ram["pressure"]:
        yield f"Memory pressure: {ram['pressure']}."
    if gpu:
        yield (f"NVIDIA: {show(gpu['free_gib'])} free of {show(gpu['total_gib'])} on one GPU. "
               f"Utilization: {show(gpu['utilization_pct'], '%')}.")
    if data["cpu_busy_pct"] is not None:
        yield f"CPU busy: {data['cpu_busy_pct']}%."
    if data["load_per_cpu"] is not None:
        yield f"One-minute load per logical CPU: {data['load_per_cpu']}."
    yield f"Project drive free: {show(data['disk_free_gib'])}."
    yield from data["warnings"]
    yield data["recommendation"]


def compare(paths):
    """Recalculate hits and warm timings from saved synthetic benchmark outputs."""
    from benchmark.__main__ import IMAGE_SHA256, cases, inside

    expected = list(cases())
    results = []
    for path in paths:
        # PowerShell 5 uses UTF-16 with a BOM when redirecting standard output.
        with open(path, "rb") as stream:
            data = json.loads(stream.read(128 * 1024))
        if not isinstance(data, dict):
            raise ValueError("Expected a benchmark report.")
        runs = data.get("process_launch_runs", [data])
        if not isinstance(runs, list) or not runs:
            raise ValueError("No benchmark runs.")
        for i, run in enumerate(runs, start=1):
            if (not isinstance(run, dict) or run.get("sha256") != IMAGE_SHA256
                    or not isinstance(run.get("rows"), list) or len(run["rows"]) != len(expected)):
                raise ValueError("Each run must use the same nine-target fixture.")
            hits, warm = 0, []
            for n, ((task, bounds), row) in enumerate(zip(expected, run["rows"])):
                if (not isinstance(row, dict) or row.get("task") != task
                        or type(row.get("ms")) is not int or not 0 <= row["ms"] <= 3600000):
                    raise ValueError("Invalid benchmark task or timing.")
                if "error" not in row:
                    if any(type(row.get(key)) is not int for key in ("x", "y")):
                        raise ValueError("Missing target coordinates.")
                    hits += inside(row["x"], row["y"], bounds)
                    if n:
                        warm.append(row["ms"])
            results.append(dict(file=Path(path).name, run=i, hits=hits, total=len(expected),
                                first_ms=run["rows"][0]["ms"], warm_samples=len(warm),
                                warm_median_ms=statistics.median(warm) if warm else None))
    return sorted(results, key=lambda r: (-r["hits"], -r["warm_samples"], r["warm_median_ms"] or 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    parser.add_argument("--compare", type=Path, nargs="+", metavar="REPORT",
                        help="Compare saved python -m benchmark JSON files. No new inference.")
    args = parser.parse_args()
    if args.compare:
        try:
            runs = compare(args.compare)
        except (ValueError, OSError, RecursionError) as exc:
            parser.error(f"Cannot compare benchmark files. {exc}")
        if args.json:
            print(json.dumps(dict(scope="synthetic pointing only", runs=runs), indent=2))
        else:
            print("Synthetic pointing only. Sorted by hits, valid warm samples, then latency.")
            for run in runs:
                print("{file} #{run}: {hits}/{total} hits, first {first_ms} ms, "
                      "warm median {warm_median_ms} ms ({warm_samples} samples).".format(**run))
    else:
        data = report()
        print(json.dumps(data, indent=2) if args.json else "\n".join([data["platform"], *summary(data)]))


if __name__ == "__main__":
    main()
