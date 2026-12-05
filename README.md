# Brand Chapter One · AI Content Studio

สตูดิโอผลิตคลิป faceless ภาษาไทย เรื่อง "จุดเริ่มต้นของแบรนด์ดัง" สำหรับ YouTube @BrandChapterOne และเพจ Facebook
คลิปยาว 16:9 วันละ 1 คลิป (2.5–4 นาที) ลง 19:00 น. (Asia/Bangkok) · งบ 0 บาท · เริ่มที่โหมด Draft

## ระบบบน Cloud (ฟรีทั้งหมด)
| ส่วน | ทำงานบน | หน้าที่ |
|---|---|---|
| ทีมบรรณาธิการ (EP, Research, Story, Script, Fact-check, Art, Final QC) | งานตั้งเวลาของ Claude บน Cloud 08:00 และ 14:00 | อ่าน `agents/*.md` + `TEAM.md` แล้วทำงานตามบทบาท บันทึกลงใบงาน |
| เสียง + เรนเดอร์ + QC อัตโนมัติ | GitHub Actions `produce.yml` | Edge TTS (Niwat) → กราฟิก Blueprint → ffmpeg → QC ไฟล์จริง + Whisper ฟังเทียบบท |
| เก็บไฟล์ | GitHub repo ส่วนตัว (ใบงาน, รายงาน, ปก) + GitHub Releases (ไฟล์วิดีโอ) | สถานะถาวร กู้งานต่อได้หลังรีสตาร์ต |
| คุมงานจากมือถือ | Cloudflare Workers + D1 (`dashboard/`) | สถานะทีม/คลิป ปุ่มพัก ส่งกลับ อนุมัติ เปิด-ปิด Auto Publish |
| คำสั่งเจ้าของ + เผยแพร่ | GitHub Actions `control.yml` → Make webhook → YouTube / Facebook | เช็กโพสต์ก่อนส่งซ้ำทุกครั้ง |

## โครงสร้าง
```
config/studio.json      ค่าตั้งต้นช่อง เวลา งบ โหมด
brand/                  โลโก้ สี ฟอนต์ (OFL) คำอ่านชื่อเฉพาะ
content/<ID>/           ใบงาน 1 เรื่อง: ticket.json research.md story.md script.json script_review.md rights.json thumbnails/ renders/
studio/ticket.py        ใบงาน ลำดับงาน เวอร์ชัน ประตูอนุมัติ งบ (เขียนไฟล์แบบ atomic)
studio/render.py        ตัดต่อ: เสียง + กราฟิก + ซับ + ดนตรี → mp4/srt/manifest
studio/qc.py            Final QC อัตโนมัติ
studio/thumbnail.py     ปก 2 แบบ + พรีวิวขนาดมือถือ
studio/publisher.py     เผยแพร่ (idempotent) + หยุด Auto Publish แล้วยกเลิกคิวบนแพลตฟอร์ม
studio/cli.py           คำสั่งของทีมและเจ้าของ
dashboard/              หน้า Dashboard มือถือ + Cloudflare Worker
tests/                  ทดสอบกู้สถานะ เวอร์ชัน งบ เผยแพร่ซ้ำ ปุ่มหยุด
```

## คำสั่งหลัก
```bash
pip install -r requirements.txt            # + ffmpeg, libraqm
python -m studio.cli status
python -m studio.render content/BCO-001    # ต้องผ่านตรวจบทก่อน
python -m studio.qc content/BCO-001
python -m studio.thumbnail content/BCO-001
python -m unittest tests.test_pipeline -v
```

## Secrets ที่ต้องใส่ใน GitHub (Settings → Secrets and variables → Actions)
| ชื่อ | ใช้ทำอะไร | สถานะ |
|---|---|---|
| CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID | deploy Dashboard | รอเจ้าของสมัคร Cloudflare |
| OWNER_PASSWORD | รหัสเข้า Dashboard | ตั้งพร้อม Cloudflare |
| SYNC_TOKEN | ให้ Actions ส่งสถานะ/รับคำสั่งจาก Dashboard | ตั้งพร้อม Cloudflare |
| MAKE_PUBLISHER_WEBHOOK, MAKE_WEBHOOK_KEY + variable PUBLISH_BACKEND=make | เผยแพร่จริงผ่าน Make | รอเชื่อม YouTube/Facebook ใน Make |
