# ตรวจรับ Helm, GitOps และแผน Staging

ใช้กับเจ้าของ staging ผู้ตรวจ Helm ผู้ดูแล IAM/State ผู้ตรวจงบ และผู้รับมอบ [คู่มือบทบาท](./APPLICATION-ROLE-ACTIONS.md) · [แบบบันทึก pre-apply](../../operations/evidence/PRE-APPLY-AUDIT.md)

| ผู้ทำ | ขั้นตรวจ | หลักฐานที่ส่งต่อ |
| --- | --- | --- |
| ผู้ตรวจ Helm | lint chart ด้วยรุ่นเดียวกับ CI แล้ว render ค่าของ staging และ production ตรวจ NetworkPolicy, ServiceAccount, security context และ image digest | revision, Helm version, digest ของ manifest และผลปฏิเสธ tag `latest` |
| ผู้ดูแล GitOps | ตรวจ ApplicationSet ว่าเปิดเฉพาะ target ที่อนุมัติ เทียบ cluster, namespace, values และ digest ที่จะอ้าง แล้วทวน health กับ sync diff บน staging ที่ได้รับอนุญาต | ApplicationSet revision, context, sync policy และผลจาก staging |
| ผู้ดูแล IAM/State | ทวนสิทธิ์ที่ service account ได้จริงและ backend ที่เข้ารหัสพร้อม lock ซ้อมแผนแบบ `provision=false` ในสำเนาแยก และตรวจไฟล์ backend หลังคำสั่งล้ม | สถานะ lock, สรุป IAM แบบตัดข้อมูล และผลทวนการคืน `backend.tf` |
| เจ้าของ staging และผู้รับมอบ | ทวนงบ แผนที่มีผลกับทรัพยากร และจุดคืนรุ่น เทียบหลักฐานที่ใช้อนุมัติกับ target และ revision เดียวกัน | ผลทบทวนงบและแผน สถานะรับมอบ และหลักฐาน restore |

Helm 3.15.4 render สอง staging pilots พร้อม NetworkPolicy และ service account ที่ปิดการ mount token ตามค่า fixture ตรวจการใช้ digest และปฏิเสธ `latest` สำเร็จ เครื่องกำเนิด GitOps เปิด dev เท่านั้น OpenTofu 1.9.1 รันแผน local แบบแยกเครือข่าย มี 13 ขั้นสร้างทรัพยากรในแผนและไม่มี Hetzner resources เตือนประมาณการ 105.85 EUR เทียบเพดานที่ตั้งไว้ 80 EUR สคริปต์คืนไฟล์ `backend.tf` หลังสำเร็จและเมื่อ init, validate หรือ plan ล้ม [การซ้อมแผน](../../infra/platform/iac/scripts/plan-staging.sh) · [เกณฑ์ staging](../../infra/platform/gitops/applications/values/staging/DEPLOYMENT.md)

พักจนเจ้าของยืนยันงบ, backend ระยะ staging, สิทธิ์ IAM, image digest และผล GitOps ของ target
