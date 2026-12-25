"""💽 Optional SSD support (feature 497).

A Raspberry Pi normally keeps everything on its SD card, which is slow (often 20-40 MB/s for writing). An SSD on USB 3
(or NVMe on a Pi 5) is 5-20 times faster, and it lasts longer when it's written to a lot. Settings → Storage shows
where Pi AI's data is, finds SSDs that are plugged in, measures how fast each one really is, and can copy the data onto
one. The copy is used from the next start, and the old copy stays where it was until you delete it.
"""
import json
import os
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
POINTER = os.path.join(HERE, "data_location.txt")       # one line: where the data folder is now (if it was moved)


def data_dir(default):
    """The data folder to use: the moved one if data_location.txt says so (and it's there), else the normal one."""
    try:
        with open(POINTER) as f:
            p = f.read().strip()
        if p and os.path.isdir(p):
            return p
    except OSError:
        pass
    return default


def _mounts():
    out = []
    try:
        with open("/proc/mounts") as f:
            for line in f:
                dev, mnt, fs = line.split()[:3]
                out.append((dev, mnt.replace("\\040", " "), fs))
    except OSError:
        pass
    return out


def _kind(dev):
    base = os.path.basename(dev)
    if base.startswith("mmcblk"):
        return "SD card"
    if base.startswith("nvme"):
        return "NVMe SSD"
    if base.startswith("sd"):
        disk = base.rstrip("0123456789")
        try:
            with open("/sys/block/%s/queue/rotational" % disk) as f:
                return "hard drive (USB)" if f.read().strip() == "1" else "SSD or USB stick"
        except OSError:
            return "USB drive"
    return "other (%s)" % (base or "unknown")


def where(path):
    """{"path", "device", "kind", "free_gb", "total_gb"} for the drive a folder is on."""
    real = os.path.realpath(path)
    best = max((m for m in _mounts() if real == m[1] or real.startswith(m[1].rstrip("/") + "/")), key=lambda m: len(m[1]), default=("?", "/", "?"))
    du = shutil.disk_usage(real)
    return {"path": real, "device": best[0], "mount": best[1], "kind": _kind(best[0]), "free_gb": round(du.free / 1e9, 1), "total_gb": round(du.total / 1e9, 1)}


def drives():
    """Fast drives that are plugged in and mounted where Pi AI can write (USB SSDs and NVMe)."""
    out = []
    for dev, mnt, fs in _mounts():
        if not dev.startswith("/dev/") or _kind(dev) == "SD card" or _kind(dev).startswith("other") or mnt in ("/", "/boot", "/boot/firmware") or fs in ("vfat", "squashfs"):
            continue
        if os.access(mnt, os.W_OK):
            out.append(where(mnt))
    return out


def speed(folder, mb=64):
    """Really writes and reads a test file: (write MB/s, read MB/s). It's deleted afterwards."""
    path = os.path.join(folder, ".pi-ai-speedtest")
    block = os.urandom(1024 * 1024)
    t0 = time.time()
    with open(path, "wb") as f:
        for _ in range(mb):
            f.write(block)
        f.flush()
        os.fsync(f.fileno())
    w = mb / max(1e-6, time.time() - t0)
    try:                                                 # (ask the computer to forget its copy, so the read is from the drive)
        fd = os.open(path, os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)
    except (AttributeError, OSError):
        pass
    t0 = time.time()
    with open(path, "rb") as f:
        while f.read(4 * 1024 * 1024):
            pass
    r = mb / max(1e-6, time.time() - t0)
    os.remove(path)
    return round(w), round(r)


def move(src, target_drive):
    """Copies the data folder onto another drive and points Pi AI at it from the next start. Returns the new folder.
    The old copy isn't deleted."""
    dst = os.path.join(target_drive, "pi-ai-data")
    if os.path.exists(dst):
        raise ValueError("There's already a pi-ai-data folder on that drive. Rename or delete it first.")
    need = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(src) for f in fs)
    if shutil.disk_usage(target_drive).free < need * 1.2 + 200e6:
        raise ValueError("Not enough free space on that drive.")
    shutil.copytree(src, dst, symlinks=True)
    n_src = sum(len(fs) for _, _, fs in os.walk(src))
    n_dst = sum(len(fs) for _, _, fs in os.walk(dst))
    if n_dst < n_src:
        raise ValueError("The copy wasn't complete (%d of %d files), so nothing was changed." % (n_dst, n_src))
    with open(POINTER + ".tmp", "w") as f:
        f.write(dst + "\n")
    os.replace(POINTER + ".tmp", POINTER)
    return {"folder": dst, "files": n_dst, "mb": round(need / 1e6)}
