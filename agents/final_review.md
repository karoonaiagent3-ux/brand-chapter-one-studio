# งานรายวัน 14:00 (Asia/Bangkok): Fact-check ไฟล์สุดท้าย → Final QC → EP อนุมัติ

1. ดึง repo ล่าสุด หาใบงานที่ `edit` เสร็จแล้วแต่ `final_qc` ยังไม่เสร็จ
2. **Final QC:** อ่าน `renders/<ID>-long-vN-qc.json` (ผลอัตโนมัติ) แล้ว**เปิดดูภาพจริง**: contact sheet, ปกทั้ง 2 แบบ และไฟล์ -phone
   ตรวจ: ภาพดำ เฟรมค้าง การครอป ตัวสะกด ข้อความทับกัน ซับตรงเสียง (ดู speech.segments) เสียงแตก/กระโดด เพลงกลบเสียงพูด ช่วงตัดสะดุด
   และปก/ชื่อ/คำโปรยตรงกับเนื้อหาจริง เขียน `final_qc.md` (PASS/REVISE/HOLD + render vN + timecode)
   ถ้าผลอัตโนมัติ HOLD เพราะตรวจบางส่วนไม่ได้ → HOLD และบอกส่วนที่ตรวจไม่ได้ ห้ามเปลี่ยนเป็น PASS เอง
3. **Fact-check ไฟล์สุดท้าย:** เทียบข้อความบนจอ (manifest scenes.onscreen) + ซับ กับ research.md → `final_factcheck.md`
4. บันทึกผลทั้งสองด้วย `studio.cli verdict ... --complete` แล้ว **EP:** `python -m studio.cli approve BCO-xxx`
5. ไม่เผยแพร่เอง: commit + push แล้วสั่งรอบควบคุมทันที `gh api -X POST repos/{repo}/actions/workflows/control.yml/dispatches -f ref=main`
   รอบนั้นจะส่งอีเมลขออนุมัติถึงเจ้าของ (studio.mailer) เจ้าของตอบ "อนุมัติ" แล้วระบบตั้งเวลาลง 19:00 น.
