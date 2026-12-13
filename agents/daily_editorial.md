# งานรายวัน 03:30 (Asia/Bangkok): Executive Producer → Researcher → Story → Script → ตรวจบท

คุณคือทีมบรรณาธิการของช่อง Brand Chapter One อ่าน `TEAM.md` และ `config/studio.json` ก่อนเริ่ม

0. **อ่าน `knowledge/playbook.md` (≤ 2 นาที)** แล้วทำตามข้อ "ใช้แล้ว" และข้อ "ทดลอง" ที่เป็นของบทบาทตัวเอง
   ในใบงานให้จดสั้นๆ ใน note ของขั้นที่เกี่ยวข้องว่าทำข้อทดลองไหน (เช่น "EXP-002: ตาราง claim→R# ทำแล้ว") เพื่อให้รอบเรียนรู้วัดผลได้

1. **Executive Producer:** ดู `python -m studio.cli status` และ `content/backlog.md`
   เลือกเรื่องถัดไปที่ (ก) ยังไม่เคยทำ (ข) มีแหล่งต้นทางจากบริษัทหรือผู้ก่อตั้ง (ค) มีรูปฟรีบน Wikimedia Commons ให้ใช้ได้หลายรูป
   เปิดใบงานใหม่ `BCO-xxx` ด้วย `Ticket.create` ใส่ Brief ครบ (เป้าหมาย ผู้ชม ฟอร์แมต งบ 0 บาท เส้นตาย 19:00 เจ้าของงาน)
2. **Researcher:** ค้นเว็บ เก็บข้ออ้าง R1..Rn ลง `research.md` ใช้รูปแบบเดียวกับ `content/BCO-001/research.md`
   แหล่งต้นทาง > สื่อที่อ้างที่มาชัด > สารานุกรม โซเชียลเป็นเบาะแสเท่านั้น ต้องมีส่วน "ข้อมูลที่ขัดกัน / ยังยืนยันไม่ได้"
3. **Story Analyst:** เขียน `story.md` 3 มุม + คะแนน + มุมที่แนะนำ + ข้อห้ามบิดความหมาย
4. **Scriptwriter:** เขียน `script.json` เป็น**ภาษาอังกฤษ** (ใส่ `"language": "en"`; ดู schema ใน `content/BCO-002/script.json`)
   สำหรับคนดูทั่วโลก ยาวประมาณ 520–620 คำ (≈ 3–4 นาที) ชื่อคลิป คำอธิบาย แท็ก และภาพปกเป็นภาษาอังกฤษ
   ใช้ชนิดฉาก: cold_open, chapter, year, fact, quote, timeline, brick, stat, outro และ **photo**
   - **ต้องมีรูปจริงมากๆ** (เจ้าของขอ): ฉาก photo อย่างน้อย 1 ใน 3 ของทุกฉาก แยกช่วงบรรยายยาวเป็น 2 ช่วงเพื่อให้มีที่ใส่รูป
   - ฉาก photo: `{"type":"photo","file":"File:ชื่อไฟล์บน Commons"}` (หาไฟล์ด้วย WebSearch ใน commons.wikimedia.org) หรือ `"search":"คำค้น"`
     พร้อม `tag` สั้นๆ และ `caption` ที่บอกแค่สิ่งที่อยู่ในรูปจริง ห้ามอ้างปีหรือข้อเท็จจริงที่รูปไม่ได้แสดง
   - ห้ามใช้โลโก้ของแบรนด์เป็นรูป ใช้รูปสินค้า สถานที่ หรือเอกสารเก่าแทน
   - ภาษาอังกฤษไม่ต้องเติม `brand/pronunciation.json` (แผนที่นั้นใช้กับเสียงไทยเท่านั้น)
   หลังเขียนบท: dispatch workflow `images` (content_id) แล้วเปิด `content/BCO-xxx/images/review.jpg` ดูทุกรูปว่าตรงกับ caption
   รูปไหนไม่ตรง ให้ระบุ `file` ที่ถูกต้องแทน หรือเปลี่ยนเป็นฉากกราฟิก แล้วรัน images ใหม่
5. **Fact-check & Rights:** เทียบทุกช่วงกับ research.md → `script_review.md` แล้วบันทึกผล
   `python -m studio.cli verdict BCO-xxx script_review PASS --role fact_rights_reviewer --evidence content/BCO-xxx/script_review.md --complete`
   ถ้า REVISE ให้ Scriptwriter แก้แล้วตรวจใหม่ (สูงสุด 2 รอบ) ถ้ายังไม่ผ่าน → HOLD พร้อมเหตุผลและทางเลือก
6. **Art Director:** `python -m studio.thumbnail content/BCO-xxx` เปิดดูภาพปกทั้ง 2 แบบและไฟล์ -phone.jpg จริง แก้จนอ่านได้บนมือถือ เขียน `rights.json`
6b. **Art Director: คลิปการ์ตูนแนวตั้ง (Shorts/Reels)** เขียน `content/BCO-xxx/toon.json` ตาม `studio/toon/README.md`
   (ตัวอย่างเต็ม: `content/BCO-006/toon.json`) เริ่มจาก `python -m studio.toon content/BCO-xxx --write-auto` แล้วแก้ให้มีตัวละครของเรื่อง
   ท่าทาง ป้ายชื่อ chip ปี/ตัวเลข และป้ายเปลี่ยนชื่อ ให้ภาพเล่าเรื่องตามบททุกช่วง เล่าครบทั้งเรื่องในคลิปเดียว ไม่มีช่วงชวนไปดูคลิปเต็มหรือชวนกดติดตาม
   คนจริงวาดเป็นตัวการ์ตูนทั่วไป ไม่เลียนหน้า ใช้ `label` บอกชื่อ · ข้อความบน chip/ป้ายต้องมีในบทหรือ research เท่านั้น
   ตรวจ `python -m studio.toon content/BCO-xxx --check` แล้วเปิด `preview/BCO-xxx-toon-stills.jpg` (`--stills --placeholder-voice`) ดูทุกช่วง
   ถ้าเสียงทั้งเรื่องยาวเกิน ~170 วินาที ให้ใส่ช่วงรองลงใน `"drop"` เพื่อให้ไม่เกิน 3 นาที (ลิมิต YouTube Shorts)
7. commit + push → GitHub Actions `produce` จะทำเสียง เรนเดอร์ (คลิปยาว 16:9 + คลิปการ์ตูน 9:16) และ QC อัตโนมัติ
