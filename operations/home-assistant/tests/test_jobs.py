"""Run: python3 -m unittest discover -s operations/home-assistant/tests"""

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as Fake

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "p1s_print"))
import jobs

CONFIG = """<config><plate><metadata key="index" value="1"/>
<metadata key="printer_model_id" value="{model}"/><metadata key="nozzle_diameters" value="0.4"/>
<metadata key="prediction" value="900"/><metadata key="weight" value="4.2"/>
{filaments}</plate></config>"""
ONE = '<filament id="{0}" type="PETG" color="#000000"/>'
PETG = ONE.format(1)
READY = {
    "model": "P1S",
    "online": "on",
    "status": "idle",
    "print_error": "off",
    "hms_errors": "off",
    "nozzle": "0.4",
    "trays": {1: {"type": "PETG", "empty": False}, 2: {"type": "Empty", "empty": True}},
}


class Jobs(unittest.TestCase):
    def file(self, model="C12", filaments=PETG, gcode=True, config=None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "a.3mf"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(
                "Metadata/slice_info.config",
                config or CONFIG.format(model=model, filaments=filaments),
            )
            if gcode:
                archive.writestr("Metadata/plate_1.gcode", "G28")
        return path

    def plate(self, **kw):
        return jobs.read_job(self.file(**kw))[0]

    def refused(self, plate=None, slot=1, **change):
        with self.assertRaises(jobs.JobError):
            jobs.check(plate or self.plate(), slot, {**READY, **change})

    def test_reads_plate(self):
        plate = self.plate()
        self.assertEqual((plate["seconds"], plate["grams"]), (900, 4.2))

    def test_refuses_bad_files(self):
        bad = self.file()
        bad.write_bytes(b"not a zip")
        dtd = '<!DOCTYPE a [<!ENTITY b "c">]><config/>'
        for path in (
            bad,
            self.file(model="C11"),
            self.file(gcode=False),
            self.file(config=dtd),
        ):
            with self.assertRaises(jobs.JobError):
                jobs.read_job(path)

    def test_good_print_passes(self):
        for status in jobs.READY_STATES:
            jobs.check(self.plate(), 1, {**READY, "status": status})

    def test_refuses_when_not_safe(self):
        for status in ("running", "pause", "prepare", "unknown", "unavailable", None):
            self.refused(status=status)
        self.refused(online="off")
        self.refused(model="P1P")
        self.refused(model=None)
        self.refused(print_error="on")
        self.refused(hms_errors="on")
        self.refused(print_error=None)
        self.refused(nozzle="0.6")
        self.refused(nozzle="unknown")
        self.refused(slot=2)
        self.refused(slot=4)
        self.refused(trays={1: {"type": "PLA", "empty": False}})
        self.refused(plate=self.plate(filaments=PETG + ONE.format(2)))

    def test_trays_follow_hardware_position(self):
        first = Fake(idx="GFG00", name="PETG black", type="PETG", color="", empty=False)
        second = Fake(idx="", name="Empty",type="Empty", color="#000000", empty=True)
        model = Fake(ams=Fake(data={0: Fake(tray=[first, second])}))
        found = jobs.trays(model)
        self.assertEqual((found[1]["type"], found[2]["empty"]), ("PETG", True))
        for broken in (None, Fake(ams=Fake(data={})), Fake(ams=Fake(data={1: None}))):
            self.assertEqual(jobs.trays(broken), {})

    def test_support_spool_never_matches(self):
        for idx, name in (("GFS02", "PLA"), ("", "Bambu Support for PLA")):
            tray = Fake(idx=idx, name=name, type="PLA", color="", empty=False)
            model = Fake(ams=Fake(data={0: Fake(tray=[tray])}))
            self.assertEqual(jobs.trays(model)[1]["type"], "Support")
            # Not even for a plate that itself declares "Support".
            plate = self.plate(filaments=PETG.replace("PETG", "Support"))
            self.refused(plate=plate, trays=jobs.trays(model))

    def test_mapping(self):
        self.assertEqual(jobs.mapping(self.plate(), 1), "0")
        self.assertEqual(
            jobs.mapping(self.plate(filaments=ONE.format(3)), 2), "-1,-1,1"
        )

    def test_id_is_safe(self):
        for title in ("ที่วางมือถือ", "../../up/one", "Phone Stand v2", "a" * 200):
            self.assertRegex(jobs.new_id(title, self.file()), jobs.JOB_ID.pattern + "$")


if __name__ == "__main__":
    unittest.main()
