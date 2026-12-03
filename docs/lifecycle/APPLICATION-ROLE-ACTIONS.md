# คู่มือขั้นปฏิบัติรายบทบาท

เจ้าของแอป ผู้ดูแล infra และผู้รับการเปลี่ยนแปลงทวน config และ readiness ก่อนนำไปใช้

ตรวจจาก Git archive ที่ revision 55b8cd94418b รัน fixture แบบตัดเครือข่าย ผ่าน 10 การทดสอบและ 0 subtests

ขั้นส่งต่อในวงจรโครงการอยู่ที่ [ROLE-HANDOFFS.md](ROLE-HANDOFFS.md)

| ID · ผู้ทำ | การกระทำและจุดเข้า | เมื่อผ่าน | เมื่อปฏิเสธหรือพัก | หลักฐาน |
|---|---|---|---|---|
| app-role-01 · เจ้าของแอป | ส่ง app definition ให้ tool เตรียม config · onboarding CLI | ส่งออก definition ที่ประกาศครบ | ปฏิเสธชื่อที่ไม่อยู่ในทะเบียน และไม่ออกไฟล์ผลเมื่อผิดรูป | fixture ตรงขั้น · [onboard-app.py](../../infra/platform/onboarding/scripts/onboard-app.py) · check `fixture-onboarding_scripts_test` |
| app-role-02 · ผู้ดูแล release | ตรวจ executable flags ของไฟล์ที่ CI ต้องรัน · Git file mode guard | ใช้ mode ใน index บน Windows และ working tree บน POSIX | ปฏิเสธไฟล์ขาดบิต execute หรืออ่าน Git ไม่ได้ | fixture ตรงขั้น · [git_file_mode.py](../../infra/platform/git_file_mode.py) · check `fixture-git_file_mode_test` |
| app-role-03 · ผู้ดูแลการเฝ้าระวัง | ตรวจสัญญา observability ก่อน rollout · observability validation | ผ่านชุดตรวจ config ที่คาดไว้ | พัก rollout เมื่อเส้นทางรับข้อมูลหรือ label ไม่ครบ | fixture ตรงขั้น · [validate-observability.py](../../infra/platform/observability/validate-observability.py) · check `observability` |
| app-role-04 · ผู้รับช่วง lab | ตรวจความพร้อมหลาย node ตาม inventory · multinode readiness | รู้ prerequisite ที่มีกับ node เป้าหมาย | พักการเปลี่ยนเมื่อข้อมูล node หรือบริการยังไม่ครบ | fixture ตรงขั้น · [validate-multinode-readiness.py](../../infra/platform/homelab/validate-multinode-readiness.py) · check `multinode` |
| app-role-05 · ผู้ทบทวน release | ตรวจนโยบาย image ก่อนเปิดใช้ · image policy validation | ชุดเอกสารและนโยบายตรงรายการตรวจ | พัก image ที่ provenance หรือ pin ยังขาด | fixture ตรงขั้น · [validate-image-policy.py](../../infra/platform/supply-chain/validate-image-policy.py) · check `image-policy` |
| app-role-06 · เจ้าของสภาพแวดล้อม | ตรวจผล plan ก่อนอนุมัติ apply · staging pre-apply audit | บันทึกผล plan ที่ทวนได้พร้อมเจ้าของ | คงรายการรอหากเปลี่ยน IAM, state หรือระบบเป้าหมายโดยยังไม่ตรวจอนุมัติ | หลักฐานบางส่วน · ตรวจ source แบบ offline แล้ว · [แบบบันทึกและขั้นทวน plan](../../operations/evidence/PRE-APPLY-AUDIT.md) · [pre-apply-audit.sh](../../infra/platform/iac/scripts/pre-apply-audit.sh) |
| app-role-07 · ผู้ตรวจการเปลี่ยนแปลง | ตรวจชุดทดสอบและขั้นเตรียมรุ่นในเครื่อง · platform-validation · fixture-git_file_mode_test · observability | เก็บผลของ revision ตาม scope และขั้นที่ repo ใช้จริง | ติดสถานะพักเมื่อยังขาดผลระบบเป้าหมายหรือ fixture ที่ข้ามเกี่ยวข้อง | fixture ตรงขั้น · [ci.yml](../../.github/workflows/ci.yml) · check `platform-validation` · check `fixture-git_file_mode_test` · check `observability` |
| app-role-08 · ผู้รับมอบ | ตรวจระบบที่ target พร้อมผู้ดูแล · ผู้ถือสิทธิ์ ระบบเป้าหมาย และการรับมอบ | ยืนยัน Helm และ target GitOps, IAM, image pin และผลตรวจจริงของ staging ก่อนรับการเปลี่ยนแปลง | พักจนเจ้าของยืนยันงบ, backend ระยะ staging, สิทธิ์ IAM, image digest และผล GitOps ของ target | หลักฐานบางส่วน · Helm, GitOps config และ OpenTofu scaffold · [ขั้นตรวจรับ](./TARGET-ACCEPTANCE.md) |

บันทึก revision, ขอบเขตสิทธิ์, ระบบเป้าหมายและผลที่เห็น ใช้รหัสอ้างอิงของหลักฐานตามที่เจ้าของระบบอนุญาต
