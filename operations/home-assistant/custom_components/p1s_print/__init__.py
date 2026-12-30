"""Print desk: pick a sliced file on a dashboard and print it on a Bambu P1S.

Sits on top of the `bambu_lab` integration, which holds the connection. A print starts only on
the request of a signed-in admin who confirms the bed is clear, and only when every check in
jobs.check passes here on the server, whatever the page shows.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from pathlib import Path

from aiohttp import web
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from . import jobs

_LOGGER = logging.getLogger(__name__)
DOMAIN = "p1s_print"
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
CARD_URL = "/p1s_print/card.js"
VERSION = "1.0.1"
ENDINGS = {
    "_print_status": "status",
    "_online": "online",
    "_print_error": "print_error",
    "_hms_errors": "hms_errors",
    "_nozzle_size": "nozzle",
}


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    folder = Path(hass.config.path("p1s_print_jobs"))
    await hass.async_add_executor_job(lambda: folder.mkdir(exist_ok=True))
    desk = Desk(hass, folder)
    for view in (JobsView, PictureView, StartView):
        hass.http.register_view(view(desk))
    card = Path(__file__).parent / "card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(card), False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")
    return True


class Desk:
    def __init__(self, hass: HomeAssistant, folder: Path) -> None:
        self.hass = hass
        self.folder = folder
        self.lock = asyncio.Lock()

    def path(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not jobs.JOB_ID.fullmatch(job_id):
            raise jobs.JobError("ไม่พบไฟล์นี้")
        path = self.folder / f"{job_id}.gcode.3mf"
        if not path.is_file():
            raise jobs.JobError("ไม่พบไฟล์นี้")
        return path

    def listing(self) -> list[dict]:
        found = []
        for path in self.folder.glob("*.gcode.3mf"):
            job_id = path.name.removesuffix(".gcode.3mf")
            try:
                plates = jobs.read_job(path)
                note = path.with_name(f"{job_id}.json")
                title = (
                    json.loads(note.read_text())["title"] if note.is_file() else job_id
                )
            except (jobs.JobError, OSError, ValueError, KeyError) as err:
                _LOGGER.warning("Skipped print file %s: %s", path.name, err)
                continue
            found.append(
                {
                    "id": job_id,
                    "title": title,
                    "added": path.stat().st_mtime,
                    "plates": plates,
                }
            )
        return sorted(found, key=lambda job: job["added"], reverse=True)

    def store(self, temp: Path, title: str) -> str:
        jobs.read_job(temp)
        job_id = jobs.new_id(title, temp)
        note = json.dumps({"title": title}, ensure_ascii=False)
        (self.folder / f"{job_id}.json").write_text(note)
        temp.replace(self.folder / f"{job_id}.gcode.3mf")
        return job_id

    def printer(self):
        """The one loaded printer: its entry id and coordinator from the bambu_lab integration."""
        loaded = self.hass.data.get("bambu_lab", {})
        found = [
            entry.entry_id
            for entry in self.hass.config_entries.async_loaded_entries("bambu_lab")
            if hasattr(loaded.get(entry.entry_id), "get_model")
        ]
        if len(found) != 1:
            raise jobs.JobError("ไม่พบเครื่องพิมพ์ในระบบ")
        return found[0], loaded[found[0]]

    def state(self) -> dict:
        entry_id, coordinator = self.printer()
        model = coordinator.get_model()
        result: dict = {
            "model": getattr(getattr(model, "info", None), "device_type", None),
            "trays": jobs.trays(model),
            # Entities the card reloads on, found without relying on tray names.
            "watch": [],
        }
        for entity in er.async_entries_for_config_entry(
            er.async_get(self.hass), entry_id
        ):
            state = self.hass.states.get(entity.entity_id)
            if state is None or entity.domain not in ("sensor", "binary_sensor"):
                continue
            if "empty" in state.attributes:  # a filament tray
                result["watch"].append(entity.entity_id)
            for ending, name in ENDINGS.items():
                if entity.entity_id.endswith(ending):
                    result[name] = state.state
                    result["watch"].append(entity.entity_id)
        return result

    async def start(self, body: dict) -> dict:
        slot, number = body.get("slot"), body.get("plate")
        if type(slot) is not int or type(number) is not int:
            raise jobs.JobError("เลือกแผ่นและช่องเส้นก่อน")
        if body.get("bed_clear") is not True or body.get("nearby") is not True:
            raise jobs.JobError("ต้องยืนยันว่าฐานว่างและมีคนอยู่ใกล้เครื่องก่อน")
        dry_run = body.get("dry_run", False)
        if type(dry_run) is not bool:
            raise jobs.JobError("คำสั่งไม่ถูกต้อง")
        if self.lock.locked():
            raise jobs.JobError("กำลังส่งงานอยู่")
        async with self.lock:
            path = await self.hass.async_add_executor_job(self.path, body.get("id"))
            plates = await self.hass.async_add_executor_job(jobs.read_job, path)
            plate = next((p for p in plates if p["plate"] == number), None)
            if plate is None:
                raise jobs.JobError("ไม่พบแผ่นนี้ในไฟล์")
            jobs.check(plate, slot, self.state())
            if dry_run:
                return {"ok": True, "started": False}
            return await self.send(path, plate, slot)

    async def send(self, path: Path, plate: dict, slot: int) -> dict:
        _, coordinator = self.printer()
        print_job = coordinator.get_model().print_job
        if not await print_job.async_ftp_upload_file(str(path), f"/{path.name}"):
            raise jobs.JobError("ส่งไฟล์เข้าเครื่องไม่สำเร็จ ยังไม่ได้เริ่มพิมพ์")
        # The upload can take a minute; the printer may have changed meanwhile.
        jobs.check(plate, slot, self.state())
        await self.hass.services.async_call(
            "bambu_lab",
            "print_project_file",
            {
                "device_id": [coordinator.get_ha_printer_device().id],
                "filepath": path.name,
                "plate": plate["plate"],
                "timelapse": False,
                "bed_leveling": True,
                "flow_cali": False,
                "vibration_cali": False,
                "layer_inspect": False,
                "use_ams": True,
                "ams_mapping": jobs.mapping(plate, slot),
            },
            blocking=True,
        )
        # Hold the lock until the printer reacts, so a second click cannot send it again.
        for _ in range(45):
            if self.state().get("status") in jobs.STARTED_STATES:
                return {"ok": True, "started": True}
            await asyncio.sleep(1)
        raise jobs.JobError("ส่งคำสั่งแล้วแต่เครื่องยังไม่เริ่ม ดูที่หน้าจอเครื่องก่อนกดซ้ำ")


class DeskView(HomeAssistantView):
    requires_auth = True

    def __init__(self, desk: Desk) -> None:
        self.desk = desk

    def admin(self, request: web.Request) -> None:
        if not request["hass_user"].is_admin:
            raise web.HTTPForbidden

    def refuse(self, err: Exception) -> web.Response:
        return self.json({"error": str(err)}, status_code=400)


class JobsView(DeskView):
    url = "/api/p1s_print/jobs"
    name = "api:p1s_print:jobs"

    async def get(self, request: web.Request) -> web.Response:
        self.admin(request)
        found = await self.desk.hass.async_add_executor_job(self.desk.listing)
        try:
            state = self.desk.state()
        except jobs.JobError as err:
            return self.json({"jobs": found, "printer": None, "error": str(err)})
        return self.json({"jobs": found, "printer": state})

    async def post(self, request: web.Request) -> web.Response:
        """Add a sliced file: the raw file is the body, its name is in the query."""
        self.admin(request)
        title = Path(request.query.get("name", "")).name[:120]
        if not title.lower().endswith(".3mf"):
            return self.refuse(jobs.JobError("ใช้ได้เฉพาะไฟล์ .3mf ที่สไลซ์แล้ว"))
        title = re.sub(r"(\.gcode)?\.3mf$", "", title, flags=re.IGNORECASE) or "job"
        run = self.desk.hass.async_add_executor_job
        # Closed below, in the executor: a with-block would do file work on the event loop.
        handle = await run(
            lambda: tempfile.NamedTemporaryFile(  # noqa: SIM115
                dir=self.desk.folder, suffix=".part", delete=False
            )
        )
        temp, size = Path(handle.name), 0
        try:
            try:
                async for chunk in request.content.iter_chunked(1 << 20):
                    size += len(chunk)
                    if size > jobs.MAX_UPLOAD:
                        raise jobs.JobError("ไฟล์ใหญ่เกิน 200 MB")
                    await run(handle.write, chunk)
            finally:
                await run(handle.close)
            return self.json({"id": await run(self.desk.store, temp, title)})
        except jobs.JobError as err:
            return self.refuse(err)
        finally:
            await run(lambda: temp.unlink(missing_ok=True))


class PictureView(DeskView):
    url = "/api/p1s_print/picture/{job_id}/{plate}"
    name = "api:p1s_print:picture"

    async def get(self, request: web.Request, job_id: str, plate: str) -> web.Response:
        self.admin(request)
        run = self.desk.hass.async_add_executor_job
        try:
            data = await run(
                jobs.picture, await run(self.desk.path, job_id), int(plate)
            )
        except (jobs.JobError, ValueError):
            data = None
        if data is None:
            return web.Response(status=404)
        return web.Response(body=data, content_type="image/png")


class StartView(DeskView):
    url = "/api/p1s_print/start"
    name = "api:p1s_print:start"

    async def post(self, request: web.Request) -> web.Response:
        self.admin(request)
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise jobs.JobError("คำสั่งไม่ถูกต้อง")
            return self.json(await self.desk.start(body))
        except (jobs.JobError, HomeAssistantError) as err:
            return self.refuse(err)
        except ValueError:
            return self.refuse(jobs.JobError("คำสั่งไม่ถูกต้อง"))
