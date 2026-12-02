# ขั้นส่งต่องานรายบทบาทของ platform-infra-kit

ทบทวนจากซอร์ส `e500e3139ca4` วันที่ 2 ธันวาคม 2026

| บทบาท | จุดเริ่มและสิ่งที่ทำ | ผลที่ส่งต่อ |
|---|---|---|
| เจ้าของงาน | กำหนด desired state กับ scope เช่น app onboarding หรือ chart/policy ก่อนแก้ | ขอบเขต ผู้รับผล และข้อที่ต้องให้เจ้าของตัดสิน |
| ผู้ปฏิบัติงาน | เมื่อขอบเขตและ input พร้อม ให้ ใช้ onboarding template และตัวตรวจ offline กับแผนที่อนุญาต | ผล candidate หรือรายการที่ยังทวนไม่ได้พร้อม revision |
| ผู้ตรวจ | เมื่อได้รับ candidate ให้ ตรวจ CI plan กับ desired state โดยแยก local validation จากการ apply | หลักฐาน expected/observed และข้อผิดพลาดที่ต้องส่งกลับ |
| ผู้รับช่วง | เมื่อทราบผลตรวจ ให้ ส่ง manifest paths และ policy failures ให้ผู้ดูแล platform | บันทึกรับมอบหรือรายการที่ยังต้องให้ owner ตัดสิน |

## เงื่อนไขพักและการส่งต่อข้อยกเว้น

พักเมื่อ target, policy หรือ rollback evidence ยังไม่ผ่านการรับรอง เก็บเหตุที่พัก, ขอบเขตที่ตรวจแล้ว, revision และผู้รับผิดชอบก่อนทำต่อ

หลักฐานที่ใช้ได้ระบุ scope และ source อ้างอิง ให้ยืนยันสิทธิ์ก่อนส่ง artifact หรือผลจาก target ให้ผู้รับอื่น

อ้างอิง [01-business-process.md](../diagrams/01-business-process.md) · [PRODUCT.md](../../PRODUCT.md) · [README.md](../../infra/platform/onboarding/README.md) · [onboard-app.py](../../infra/platform/onboarding/scripts/onboard-app.py) · [platform-validate.yml](../../.github/workflows/platform-validate.yml)
