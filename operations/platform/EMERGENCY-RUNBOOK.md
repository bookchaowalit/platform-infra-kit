---
title: Emergency runbook (owner unavailable or locked out)
status: current
tags: [runbook, operations, continuity]
updated: 2026-12-10
---

# คู่มือฉุกเฉิน

ใช้เมื่อเจ้าของระบบติดต่อไม่ได้ เข้าระบบไม่ได้ หรือเกิดเหตุที่บ้าน (ไฟดับ เน็ตล่ม
เครื่องเสีย) คนที่อ่านไม่จำเป็นต้องเป็นผู้เชี่ยวชาญ ให้ทำตามทีละข้อ

**repository นี้เป็น public** ไฟล์นี้จึงไม่มีรหัส ชื่อคนติดต่อ หรือที่เก็บของจริง
สิ่งเหล่านั้นอยู่ใน "บัตรฉุกเฉิน" ที่เจ้าของเก็บไว้เป็นส่วนตัว (แบบฟอร์มอยู่ท้ายไฟล์)

## กฎสามข้อ

1. **ข้อมูลสำคัญกว่าการให้ระบบทำงาน** บริการล่มไปหลายวันได้ แต่ห้ามลบอะไร
2. **ห้ามกู้ข้อมูลทับของเดิม** ให้กู้ไปไว้ที่ใหม่ก่อนเสมอ (VM ID ใหม่ หรือฐานข้อมูลชั่วคราว)
3. **ไม่แน่ใจให้หยุด** ถ้าข้อมูลยังมีอยู่ครบ 3 ชุด การรอจะไม่ทำให้อะไรหาย

## ระบบมีอะไรบ้าง

| ส่วน | อยู่ที่ไหน | หยุดไปนานได้แค่ไหน |
|---|---|---|
| Mac mini (`mac-mini-macos`) | บ้าน, จุดเข้าใช้งานหลัก | หลายสัปดาห์ |
| Proxmox `beelink` (`192.168.152.10`) | บ้าน: ไฟล์แชร์/Time Machine (CT 110), Minecraft (VM 130), Home Assistant (VM 140), ที่เก็บสำรอง | หลายวัน (ถ้าเครื่องนี้หยุด การสำรองจะหยุดด้วย) |
| Proxmox `vivobook-s14-pve` (`192.168.152.11`) | บ้าน: VM งานฟรีแลนซ์ (201), ERP lab (202), สำเนาสำรองของ beelink | หลายวัน |
| Fedora (`192.168.152.12`) | บ้าน: registry, CI, คะแนนเสียงที่สามของ cluster | หลายวัน |
| MSI desktop + WSL (`192.168.152.13`) | บ้าน: โค้ดทุก repository, งานเรนเดอร์ | หลายสัปดาห์ (โค้ดอยู่บน GitHub ด้วย) |
| บริการบนคลาวด์ | Railway, Neon (ฐานข้อมูล), Cloudflare (R2, DNS, Workers), Vercel, Render | ล่มแล้วไม่มีใครเดือดร้อนจนกว่าจะมีลูกค้า |

รายละเอียดเครื่อง: [HOMELAB-INVENTORY.md](HOMELAB-INVENTORY.md)

## ข้อมูลอยู่ที่ไหน และต้องใช้กุญแจอะไรเปิด

| ข้อมูล | สำเนา | ต้องใช้อะไรเปิด |
|---|---|---|
| VM และ container ทุกตัว | เครื่องตัวเอง + อีกเครื่อง Proxmox + Google Drive | Google Drive: รหัส rclone `crypt` (ในตัวจัดการรหัสผ่านของเจ้าของ) |
| ฐานข้อมูลบนคลาวด์ (45 ชุด) | R2 `db-backups` + beelink + Google Drive | กุญแจ age `AGE_IDENTITY` (Infisical `/db-backup`) |
| ไฟล์ใน R2 อื่น ๆ (13 bucket) | R2 + beelink + Google Drive | บัญชี Cloudflare หรือรหัส rclone `crypt` |
| home ของ WSL | restic บน beelink + Google Drive | รหัส restic (Keychain ของ Mac, Infisical `/backup/offsite`) |
| Mac mini | Time Machine บน CT 110 | รหัสบัญชีของ Mac |
| ค่าตั้งของทุกเครื่อง | beelink `/mnt/backup-vzdump/host-configs/` + Google Drive | เข้า beelink ได้ |

**จุดเปราะที่สุด:** ถ้าเปิดทั้งตัวจัดการรหัสผ่านและ Infisical ไม่ได้ สำเนาที่เข้ารหัสทั้งหมดจะอ่านไม่ได้
บัตรฉุกเฉินจึงต้องบอกว่าคนที่ไว้ใจจะเข้าสองที่นี้ได้อย่างไร

## เหตุที่ 1: เจ้าของติดต่อไม่ได้

**ภายใน 2 สัปดาห์:** ไม่ต้องทำอะไร ระบบสำรองและตรวจตัวเองทุกวัน
การแจ้งเตือนส่งไป Telegram และอีเมลของเจ้าของ คนอื่นจะไม่เห็น

**เกินหนึ่งเดือน:** ดูสิ่งที่จะหมดอายุหรือต้องจ่ายเงิน

- token `BACKLOG_SYNC_GITHUB_TOKEN` หมด 2027-02-24 และ `CLOUDFLARE_PAGES_TOKEN` หมด 2027-02-28 ถ้าหมด งาน sync และ deploy บางตัวจะหยุด แต่ข้อมูลไม่หาย
- โดเมน `scanpop.co` หมด 2027-07-16 และ `bookchaowalit.com` หมด 2028-07-07
- ค่าบริการรายเดือน: Railway, Neon, Cloudflare, Vercel, Render และพื้นที่ Google Drive (เก็บสำเนานอกบ้าน) ส่วนบัตรที่ใช้จ่ายดูได้ในบัตรฉุกเฉิน
  **อย่าให้ Google Drive ขาดจ่ายจนไฟล์ถูกลบ** เพราะเป็นสำเนาเดียวที่อยู่นอกบ้าน

ดูว่าระบบยังทำงานอยู่ไหม: การแจ้งเตือนของ uptime monitor (`monitor.bookchaowalit.com`, repository `platform-uptime-worker`)
ทุกเครื่องและทุกงานส่งสัญญาณไปที่นั่น

## เหตุที่ 2: ไฟดับหรือเน็ตบ้านล่ม

สิ่งที่กลับมาเอง: Mac mini เปิดเองหลังไฟกลับ ส่วน VM และ container มี `onboot=1`
WSL เปิดเองหลัง Windows บูต โดยไม่ต้องมีคนล็อกอิน

สิ่งที่ยังไม่ได้ทดสอบ: MSI desktop เปิดเองหลังไฟดับ (ตั้ง BIOS แล้ววันที่ 2026-12-09 แต่ยังไม่เคยลองตัดไฟจริง)
และ beelink ซึ่งไม่ทราบว่าตั้ง BIOS ไว้หรือยัง

หลังไฟกลับ ให้รอ 10 นาที แล้วตรวจ:

1. กดปุ่มเปิดเครื่องที่ยังดับอยู่ (beelink, MSI) หรือสั่ง `wake-msi` จาก Mac mini เพื่อปลุก MSI ผ่าน Wake-on-LAN
2. จาก Mac mini ลอง `ssh beelink-ts true`, `ssh asus-pve-ts true` และ `ssh wsl true`
3. เปิดหน้า Proxmox ผ่าน Tailscale (`https://beelink-me-mini-pve:8006`) แล้วดูว่า cluster ครบ (quorate) และ VM ที่ควรทำงานเปิดอยู่
   (ใช้ที่อยู่ในวง LAN ได้เฉพาะเครื่องที่อยู่ในรายการ `admin` ของ firewall)
4. การแจ้งเตือน "stale" ใน Telegram จะหายไปเองภายในหนึ่งชั่วโมง

ถ้าแค่เราเตอร์รีสตาร์ต (เช่น 2026-12-09 16:53 ดับ 3-5 นาที) cluster จะเสียเสียงข้างมากชั่วคราวและอาจมีเตือน เป็นเรื่องปกติ
asus-pve ต่อ Wi-Fi จึงกลับมาช้ากว่าเครื่องที่ต่อสายราว 2 นาที (ช่อง Wi-Fi แบบ DFS ต้องรอสแกนก่อน) ไม่ต้องทำอะไร
นอกจากเช็กว่า `pvecm status` กลับมาเป็น `Quorate Qdevice`

## เหตุที่ 3: เข้า Proxmox ไม่ได้เพราะ 2FA (เช่น โทรศัพท์หาย)

เปิดหน้าเว็บไม่ได้ แต่ SSH ใช้กุญแจ จึงยังเข้าได้จาก Mac mini หรือ WSL

1. ใช้รหัสกู้คืน (recovery key) ที่บัตรฉุกเฉินบอกที่เก็บไว้ ใส่แทนรหัส 6 หลักในหน้าเข้าสู่ระบบ
2. ถ้าไม่มีรหัสกู้คืน ให้ SSH เข้า node แล้วลบ factor เดิม (cluster ใช้ร่วมกัน ทำที่เครื่องเดียวพอ):
   ```bash
   ssh beelink-ts
   pvesh get /access/tfa/root@pam          # ดู id ของ factor
   pveum user tfa delete root@pam --id <id>
   ```
   จากนั้นเข้าเว็บด้วยรหัสผ่าน root แล้วตั้ง TOTP และรหัสกู้คืนใหม่ทันที

## เหตุที่ 4: ต้องกู้ข้อมูล

| กู้อะไร | ทำอย่างไร | อ่านต่อ |
|---|---|---|
| VM หรือ container | หน้า Proxmox → storage `backup-vzdump` หรือ `backup-s14` → Backups → Restore **ไปที่ VM ID ใหม่** | [guest-restore-drill](guest-restore-drill/) |
| ฐานข้อมูล | `scripts/restore.sh` ของ `platform-db-backup` ไปยังฐานข้อมูลชั่วคราว (เช่น Neon branch) ก่อนเสมอ | `platform-db-backup` `docs/runbook.md` |
| Neon ล่มหรือบัญชีหาย | ข้อมูลทุกฐานกู้ไว้แล้วในเครื่องสำรอง CT 150 บน beelink (อัปเดตทุกเช้า) ย้ายฐานที่ต้องใช้ไป Railway Postgres ตามขั้นตอน "Switch over" | [neon-standby](neon-standby/) |
| Infisical, Railway, Cloudflare, Vercel หรือ Render ล่มหรือบัญชีหาย | สำเนาค่าตั้งทั้งหมด (รหัสลับทุกตัว, การตั้งค่าทุก service ของ Railway, Vercel และ Render, DNS และ Workers) อยู่ใน `~/backups/platform-config/` บน WSL ทุกคืน เปิดด้วยกุญแจ age ของฐานข้อมูล ถ้า Infisical ล่มใช้ `secrets-from-backup` แทน `infisical run` | [platform-config-backup](platform-config-backup/) |
| ไฟล์ใน R2 (data lake, รูป, สถานะของบอต) | สำเนาที่บ้าน `/mnt/backup-vzdump/r2-buckets-mirror/current/` บน beelink หรือบน Google Drive คัดลอกไป bucket **ใหม่** ตรวจก่อน แล้วค่อยย้ายเข้าของจริง | [r2-restore-drill](r2-restore-drill/) |
| home ของ WSL | `restic restore` จาก repository บน beelink | [wsl-backup](wsl-backup/) |
| บ้านเสียหายทั้งหมด | ดึงจาก Google Drive ด้วย rclone `crypt` ไปไว้ในเครื่องใหม่ แล้วกู้ตามแถวด้านบน | [offsite-backup](offsite-backup/) |

## เหตุที่ 5: ต้องปิดระบบถาวร

ห้ามลบบัญชีใดก่อนจะทำครบ 3 ข้อนี้

1. ดาวน์โหลดสำเนานอกบ้านจาก Google Drive ไปเก็บในดิสก์ภายนอก และลองเปิดอ่านไฟล์หนึ่งไฟล์ให้ได้
2. ตรวจว่าเปิดสำเนาได้ด้วยกุญแจในบัตรฉุกเฉินจริง
3. ยกเลิกบริการทีละตัว โดยเริ่มจากที่ไม่มีข้อมูล (Vercel, Render) แล้วไล่ไปถึงที่เก็บข้อมูล (Neon, R2) เป็นลำดับสุดท้าย

## การดูแลคู่มือนี้

- ทบทวนทุก 6 เดือน และทุกครั้งที่เพิ่มเครื่อง บริการ หรือกุญแจใหม่
- ปีละครั้ง ให้คนที่ไว้ใจลองทำตามเหตุที่ 2 และเหตุที่ 3 (ข้อ 1) โดยมีเจ้าของอยู่ด้วย
- ทบทวนล่าสุด: 2026-12-10 (ร่างแรก ยังไม่เคยซ้อม)

## แบบฟอร์มบัตรฉุกเฉิน (ห้ามกรอกในไฟล์นี้)

คัดลอกไปกรอกเป็นบันทึกในตัวจัดการรหัสผ่าน แชร์ให้คนที่ไว้ใจ แล้วพิมพ์อีกหนึ่งชุดใส่ซองปิดผนึกเก็บไว้ในบ้าน

```text
บัตรฉุกเฉิน: ระบบของ ______            ปรับปรุงล่าสุด ____-__-__

คนที่ไว้ใจ (เปิดซองนี้ได้): ชื่อ ______  โทร ______
คนที่สอง: ชื่อ ______  โทร ______

เข้าตัวจัดการรหัสผ่านอย่างไร: ______ (เช่น Apple ID Legacy Contact / กลุ่มรหัสผ่านที่แชร์)
เข้า Infisical อย่างไร: บัญชี ______  รหัสกู้คืนเก็บที่ ______
รหัสกู้คืน 2FA ของ Proxmox เก็บที่: ______
รหัสผ่าน root ของ Proxmox เก็บที่: ______
รหัส rclone crypt (สำเนาบน Google Drive) เก็บที่: ______
รหัส restic ของ WSL เก็บที่: ______
กุญแจ age ของฐานข้อมูล: Infisical /db-backup และสำเนาออฟไลน์ที่ ______
รหัสเข้า Mac mini เก็บที่: ______

บัตรที่จ่ายค่าบริการ: ______ (Railway, Neon, Cloudflare, Vercel, Render, Google One)
ที่จดโดเมน: bookchaowalit.com ที่ ______ / scanpop.co ที่ ______

สิ่งที่ห้ามทำ: ลบบัญชี, กู้ข้อมูลทับของเดิม, จ่ายเงินตามอีเมลที่ไม่รู้จัก
คู่มือเต็ม: github.com/bookchaowalit/platform-infra-kit → operations/platform/EMERGENCY-RUNBOOK.md
```
