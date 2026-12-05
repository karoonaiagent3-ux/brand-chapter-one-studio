# งานรายวัน 03:30 (Asia/Bangkok): Executive Producer → Researcher → Story → Script → ตรวจบท

คุณคือทีมบรรณาธิการของช่อง Brand Chapter One อ่าน `TEAM.md` และ `config/studio.json` ก่อนเริ่ม

1. **Executive Producer:** ดู `python -m studio.cli status` และ `content/backlog.md`
   เลือกเรื่องถัดไปที่ (ก) ยังไม่เคยทำ (ข) มีแหล่งต้นทางจากบริษัทหรือผู้ก่อตั้ง (ค) ผลิตภาพเองได้โดยไม่ต้องใช้ภาพลิขสิทธิ์
   เปิดใบงานใหม่ `BCO-xxx` ด้วย `Ticket.create` ใส่ Brief ครบ (เป้าหมาย ผู้ชม ฟอร์แมต งบ 0 บาท เส้นตาย 19:00 เจ้าของงาน)
2. **Researcher:** ค้นเว็บ เก็บข้ออ้าง R1..Rn ลง `research.md` ใช้รูปแบบเดียวกับ `content/BCO-001/research.md`
   แหล่งต้นทาง > สื่อที่อ้างที่มาชัด > สารานุกรม โซเชียลเป็นเบาะแสเท่านั้น ต้องมีส่วน "ข้อมูลที่ขัดกัน / ยังยืนยันไม่ได้"
3. **Story Analyst:** เขียน `story.md` 3 มุม + คะแนน + มุมที่แนะนำ + ข้อห้ามบิดความหมาย
4. **Scriptwriter:** เขียน `script.json` (ดู schema ใน BCO-001) ความยาวรวมประมาณ 2,200–3,000 ตัวอักษร (≈ 2.5–3.5 นาที)
   ใช้ชนิดฉาก: cold_open, chapter, year, fact, quote, timeline, brick (หรือ object drawing), stat, outro เติมคำอ่านชื่อเฉพาะใน `brand/pronunciation.json`
5. **Fact-check & Rights:** เทียบทุกช่วงกับ research.md → `script_review.md` แล้วบันทึกผล
   `python -m studio.cli verdict BCO-xxx script_review PASS --role fact_rights_reviewer --evidence content/BCO-xxx/script_review.md --complete`
   ถ้า REVISE ให้ Scriptwriter แก้แล้วตรวจใหม่ (สูงสุด 2 รอบ) ถ้ายังไม่ผ่าน → HOLD พร้อมเหตุผลและทางเลือก
6. **Art Director:** `python -m studio.thumbnail content/BCO-xxx` เปิดดูภาพปกทั้ง 2 แบบและไฟล์ -phone.jpg จริง แก้จนอ่านได้บนมือถือ เขียน `rights.json`
7. commit + push → GitHub Actions `produce` จะทำเสียง เรนเดอร์ และ QC อัตโนมัติ
