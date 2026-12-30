"""Print files and the checks before a print. Standard library only, so it can be tested alone."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

P1S_MODEL = "C12"
MAX_UPLOAD = 200 * 1024 * 1024
MAX_ENTRY = 10 * 1024 * 1024
READY_STATES = ("idle", "finish", "failed")
STARTED_STATES = ("prepare", "slicing", "running")
JOB_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")


class JobError(Exception):
    """A reason the person at the printer can act on (Thai, shown as it is)."""


def _entry(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_ENTRY:
        raise JobError("ไฟล์นี้มีข้อมูลข้างในใหญ่ผิดปกติ")
    return archive.read(info)


def _plate(
    archive: zipfile.ZipFile, names: set[str], node: ElementTree.Element
) -> dict | None:
    meta = {m.get("key"): m.get("value") for m in node.findall("metadata")}
    number = int(meta.get("index") or 0)
    if f"Metadata/plate_{number}.gcode" not in names:
        return None
    extra = _entry(archive, f"Metadata/plate_{number}.json")
    return {
        "plate": number,
        "model": meta.get("printer_model_id"),
        "nozzle": meta.get("nozzle_diameters"),
        "seconds": int(float(meta.get("prediction") or 0)),
        "grams": float(meta.get("weight") or 0),
        "bed": json.loads(extra).get("bed_type") if extra else None,
        "picture": f"Metadata/plate_{number}.png" in names,
        "filaments": [
            {"id": int(f.get("id")), "type": f.get("type"), "color": f.get("color")}
            for f in node.findall("filament")
        ],
    }


def read_job(path: Path) -> list[dict]:
    """The sliced plates in a .3mf file. Raises JobError when it cannot be printed as it is."""
    try:
        with zipfile.ZipFile(path) as archive:
            raw = _entry(archive, "Metadata/slice_info.config")
            names = set(archive.namelist())
            if raw is None or not any(
                re.fullmatch(r"Metadata/plate_\d+\.gcode", n) for n in names
            ):
                raise JobError("ไฟล์นี้ยังไม่ได้สไลซ์ ต้องสไลซ์สำหรับ P1S ก่อน")
            if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                raise JobError("อ่านข้อมูลในไฟล์ไม่ได้")
            nodes = ElementTree.fromstring(raw).findall("plate")
            plates = [p for node in nodes if (p := _plate(archive, names, node))]
    except (
        zipfile.BadZipFile,
        ElementTree.ParseError,
        ValueError,
        TypeError,
        AttributeError,
    ) as err:
        raise JobError("อ่านไฟล์นี้ไม่ได้ ไฟล์อาจเสีย") from err
    if not plates:
        raise JobError("ไม่พบแผ่นที่สไลซ์แล้วในไฟล์นี้")
    if any(p["model"] != P1S_MODEL for p in plates):
        raise JobError("ไฟล์นี้ไม่ได้สไลซ์สำหรับ P1S ห้ามใช้ อาจทำให้เครื่องเสีย")
    return plates


def picture(path: Path, plate: int) -> bytes | None:
    with zipfile.ZipFile(path) as archive:
        return _entry(archive, f"Metadata/plate_{int(plate)}.png")


def new_id(title: str, path: Path) -> str:
    """A name that is safe on the printer's card and never collides with another file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    return f"{slug or 'job'}-{digest.hexdigest()[:8]}"


def trays(model) -> dict[int, dict]:
    """Slots 1-4 of the first AMS, by their position in the hardware, not by entity names."""
    try:
        return {
            slot: {
                "name": tray.name,
                # Support spools report their base material (e.g. PLA); never match them.
                "type": "Support"
                if str(tray.idx).startswith("GFS") or "support" in str(tray.name).lower()
                else tray.type,
                "color": tray.color,
                "empty": tray.empty,
            }
            for slot, tray in enumerate(model.ams.data[0].tray[:4], start=1)
        }
    except (AttributeError, IndexError, KeyError, TypeError):
        return {}


def check(plate: dict, slot: int, state: dict) -> None:
    """Refuse a print that should not start. `state` is what the printer reports now."""
    if state.get("model") != "P1S":
        raise JobError("เครื่องที่เชื่อมต่ออยู่ไม่ใช่ P1S ห้ามใช้หน้านี้พิมพ์")
    if state.get("online") != "on":
        raise JobError("เครื่องพิมพ์ไม่ได้ออนไลน์")
    if state.get("status") not in READY_STATES:
        raise JobError("เครื่องไม่ว่าง หรือยังไม่พร้อมพิมพ์")
    if state.get("print_error") != "off" or state.get("hms_errors") != "off":
        raise JobError("เครื่องแจ้งข้อผิดพลาดอยู่ ต้องแก้ก่อน")
    if len(plate["filaments"]) != 1:
        raise JobError("หน้านี้พิมพ์ได้ทีละสีเท่านั้น")
    tray = state.get("trays", {}).get(slot)
    if not tray or tray.get("empty") is not False:
        raise JobError(f"ช่อง {slot} ไม่มีเส้น")
    want, have = plate["filaments"][0]["type"], tray.get("type")
    if not want or want != have or have == "Support":
        raise JobError(f"ชนิดเส้นไม่ตรง ไฟล์ใช้ {want} แต่ช่อง {slot} เป็น {have}")
    try:
        same = float(plate["nozzle"]) == float(state.get("nozzle"))
    except (TypeError, ValueError):
        same = False
    if not same:
        raise JobError(
            f"ขนาดหัวพิมพ์ไม่ตรง ไฟล์ใช้ {plate['nozzle']} แต่เครื่องเป็น {state.get('nozzle')}"
        )


def mapping(plate: dict, slot: int) -> str:
    """Filament number in the file -> slot, counted from 0; -1 for numbers the plate does not use."""
    number = plate["filaments"][0]["id"]
    return ",".join(["-1"] * (number - 1) + [str(slot - 1)])
