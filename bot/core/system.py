"""Нагрузка, память, диск."""
import os
import shutil


def system_info() -> dict:
    mem = {}
    with open("/proc/meminfo") as fh:
        for line in fh:
            key, value = line.split(":")
            mem[key] = int(value.split()[0]) * 1024
    with open("/proc/uptime") as fh:
        uptime = float(fh.read().split()[0])
    disk = shutil.disk_usage("/")
    return {"load": os.getloadavg(), "cpus": os.cpu_count(), "uptime": uptime,
            "mem_used": mem["MemTotal"] - mem["MemAvailable"], "mem_total": mem["MemTotal"],
            "disk_used": disk.used, "disk_total": disk.total,
            "reboot": os.path.exists("/var/run/reboot-required")}
