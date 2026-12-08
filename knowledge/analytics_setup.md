# เชื่อม YouTube Analytics (อ่านอย่างเดียว ฟรี) · ทำโดยเจ้าของ บนคอมพิวเตอร์

**สถานะ 2026-12-08:** สร้างโปรเจกต์ `bco-analytics`, เปิด YouTube Analytics API, ตั้ง consent (External) และเพิ่ม test user แล้ว
แต่ปุ่ม **Publish app ถูกล็อก** ("complete your configuration on the Branding page") ทั้งที่ Branding ครบ เป็นปัญหาฝั่ง Google ที่มีคนรายงานหลายราย
ยังไม่มีวิธีแก้ที่ยืนยันได้ (discuss.google.dev/t/402925, /414446) จึงใช้โหมด **Testing**: สิทธิ์หมดอายุทุก 7 วัน ต้องขอ refresh token ใหม่ (ขั้น 5–6) สัปดาห์ละครั้ง
workflow จะขึ้นคำเตือนเมื่อ token หมดอายุ

**ทางเสริมที่ไม่หมดอายุ (แนะนำทำคู่กัน):** API key ของ YouTube Data API ให้ตัวเลขสาธารณะ (วิว ไลก์ คอมเมนต์) ทุกวัน แต่ไม่มีเวลาดู/retention
เปิด YouTube Data API v3 ใน bco-analytics → Credentials → Create credentials → API key → Restrict key ให้ใช้ได้แค่ YouTube Data API v3 → ใส่เป็น secret `YT_API_KEY`

ผลลัพธ์: ทุกคืน 23:20 (เวลากรุงเทพฯ) workflow `analytics` อ่านสถิติคลิปที่เผยแพร่แล้วลง `knowledge/performance.json`
แล้วรอบเรียนรู้ 23:47 ใช้ข้อมูลนี้ในรีวิวหลังผลิต สิทธิ์ที่ให้คือ `yt-analytics.readonly` อย่างเดียว (ดูสถิติ แก้หรือโพสต์อะไรไม่ได้)

1. เปิด https://console.cloud.google.com ด้วยบัญชี Google ที่เป็นเจ้าของช่อง → สร้างโปรเจกต์ใหม่ เช่น `bco-analytics`
2. APIs & Services → Library → ค้น **YouTube Analytics API** → Enable
3. Google Auth Platform (OAuth consent screen) → Get started → User type **External** ใส่ชื่อแอปและอีเมล
   ที่ **Audience** ถ้ากด **Publish app** ได้ ให้เป็น *In production* (ไม่หมดอายุ) ถ้ากดไม่ได้ ให้อยู่ Testing และเพิ่มอีเมลที่ดูแลช่องเป็น Test user (ทำแล้ว)
4. Clients → Create client → ประเภท **Web application** → Authorized redirect URIs ใส่ `https://developers.google.com/oauthplayground`
   → Create แล้วคัดลอก **Client ID** และ **Client secret**
5. เปิด https://developers.google.com/oauthplayground → ไอคอนเฟือง (มุมขวาบน) → ติ๊ก **Use your own OAuth credentials** → วาง Client ID/secret
   → ช่อง "Input your own scopes" ใส่ `https://www.googleapis.com/auth/yt-analytics.readonly` → **Authorize APIs**
   → ล็อกอิน แล้ว**เลือกช่อง Brand Chapter One** (ถ้าเป็น Brand Account ให้เลือกช่องนี้ ไม่ใช่บัญชีส่วนตัว) → Allow
   → กด **Exchange authorization code for tokens** → คัดลอก **Refresh token**
6. GitHub: repo brand-chapter-one-studio → Settings → Secrets and variables → Actions → New repository secret 3 ตัว:
   `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
7. บอกทีมใน thread ว่าใส่แล้ว ทีมจะสั่ง workflow `analytics` รอบทดสอบและตรวจว่าตัวเลขตรงกับ YouTube Studio

**ยกเลิกเมื่อไหร่ก็ได้:** https://myaccount.google.com/permissions ลบสิทธิ์แอปนี้ และลบ secrets 3 ตัวใน GitHub
**ค่าใช้จ่าย:** API นี้ไม่คิดเงิน ไม่ต้องผูกบัตร · **ข้อจำกัด:** ข้อมูลช้า ~1-2 วัน, กราฟ retention ต้องมีคนดูพอสมควรจึงจะขึ้น, ยังไม่รวม Facebook
