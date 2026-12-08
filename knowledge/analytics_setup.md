# เชื่อม YouTube Analytics (อ่านอย่างเดียว ฟรี) · ทำครั้งเดียวโดยเจ้าของ ~15 นาที บนคอมพิวเตอร์

ผลลัพธ์: ทุกคืน 23:20 (เวลากรุงเทพฯ) workflow `analytics` อ่านสถิติคลิปที่เผยแพร่แล้วลง `knowledge/performance.json`
แล้วรอบเรียนรู้ 23:47 ใช้ข้อมูลนี้ในรีวิวหลังผลิต สิทธิ์ที่ให้คือ `yt-analytics.readonly` อย่างเดียว (ดูสถิติ แก้หรือโพสต์อะไรไม่ได้)

1. เปิด https://console.cloud.google.com ด้วยบัญชี Google ที่เป็นเจ้าของช่อง → สร้างโปรเจกต์ใหม่ เช่น `bco-analytics`
2. APIs & Services → Library → ค้น **YouTube Analytics API** → Enable
3. Google Auth Platform (OAuth consent screen) → Get started → User type **External** ใส่ชื่อแอปและอีเมล
   แล้วที่ **Audience** กด **Publish app** ให้เป็น *In production*
   (ถ้าค้างที่ Testing สิทธิ์จะหมดอายุทุก 7 วัน · ตอนอนุญาตจะเห็นคำเตือน "Google hasn't verified this app" เพราะเป็นแอปของคุณเอง กด Advanced → Go to ... ได้)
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
