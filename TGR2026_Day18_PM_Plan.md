# รายงานแผนงานประจำวัน: TESA Top Gun Rally 2026 (18 พ.ย. 2569)
**หัวข้อโครงการ:** ระบบซื้อขายกาแฟโรบัสต้าสารเขียวอัตโนมัติ (Track 3 Autonomous Green Robusta Trading Agent)  
**อ้างอิงฟอร์มมาตรฐาน:** `TGR2026-PM-Kit\Training\Template\TGR2026_PM_Template.xlsx` (Tab 1: Project Planner, Tab 2: Risk)

---

## Tab 1: Project Planner (ตารางแผนปฏิบัติการประจำวัน)

| No | ACTIVITY | Group | Response By | ต่อจาก (No.) | AC เกณฑ์รับงาน | PLAN START | PLAN DURATION | ACTUAL START | ACTUAL DURATION | Plan B ถ้าไม่ทัน |
|:---:|---|:---:|:---:|:---:|---|:---:|:---:|:---:|:---:|---|
| **1** | วิเคราะห์กติกาและปรับจูนโมเดลราคา Linear Regression Decay (+8% ถึง -18% พร้อม Sharper Drop 75% ที่ R7-R8) | 3 | ทีม Track 3 | - | โมเดลราคาคำนวณราคาเปิดเหนือตลาด +8% ในรอบ 1 และลดระดับลงจนถึง -18% ในรอบ 8 โดยไม่ต่ำกว่า Floor 0.80 | เช้า | 1 ช่วง | เช้า | 1 ช่วง | ใช้สูตร Fixed Linear Discount ตามตารางอ้างอิง |
| **2** | พัฒนาตัวกรอง Candidate, Blacklist SPEC_MISMATCH และปรับแต่ง Compact Prompt | 3 | ทีม Track 3 | 1 | ระบบตัดคู่ (lot, buyer) ที่เคยติด SPEC_MISMATCH ออก, ควบคุม Token ไม่เกิน 1,500 tokens และ Latency < 2.5 วินาที | สาย | 1 ช่วง | สาย | 1 ช่วง | ใช้ Rule-based Fallback กรองคู่ค้าโดยตรงโดยไม่ผ่าน LLM |
| **3** | ซ้อมรบเสมือนจริงใน Sandbox (Dry-Run 8 รอบ) และตรวจสอบความพร้อมระบบ (Pre-flight Check) | 3 | ทีม Track 3 | 2 | Agent ซื้อขายจบ 8 รอบใน Sandbox เคลียร์สต็อก 100% (0 kg unsold), PR $\ge$ 0.90, เคลียร์ Background Process เรียบร้อย | บ่าย | 1 ช่วง | บ่าย | 1 ช่วง | ใช้ผลทดสอบและคอนฟิกจาก Commit ล่าสุดที่ผ่านเกณฑ์ |
| **4** | เข้าสู่การแข่งขัน Stage 2 (Appraisal Phase, Practice Round และ Real Trading 8 รอบ) | 3 | ทีม Track 3 | 3 | Agent เข้าเทรดอัตโนมัติครบ 8 รอบ ยื่น Bid สำเร็จตามเวลา ปิดการขายได้ทั้งหมดโดยไม่ถูกปรับ Salvage Floor | บ่าย | 1 ช่วง | บ่าย | 1 ช่วง | ตัดเข้าโหมด Rule-based Autonomous ทันทีเมื่อเกิดปัญหาการเชื่อมต่อ |
| **5** | วิเคราะห์ผลการเทรดและปรับแต่งระบบหลังแข่ง (Post-Competition Tuning & Parameter Refinement) | 3 | ทีม Track 3 | 4 | สรุป Trade Log, วิเคราะห์ผลกำไรสุทธิ และปรับจูนพารามิเตอร์ราคา/เงื่อนไขของ Agent ให้พร้อมสำหรับการประเมินผล | เย็น | 1 ช่วง | เย็น | 1 ช่วง | สรุปเฉพาะตัวเลขกำไรและเหตุการณ์ Rejected Bids หลัก |

---

## Tab 2: Risk Register (ตารางบริหารความเสี่ยง)

| ลำดับ | ถ้า...อาจทำให้... | กลุ่ม | ประเภท | โอกาส 1 ถึง 5 | รุนแรง 1 ถึง 5 | ระดับ | Trigger สัญญาณเตือน | Owner | ลดตอนนี้ (ทำก่อนเกิด) | แผนสำรอง (ถ้าเกิดแล้ว) | สถานะ |
|:---:|---|:---:|:---:|:---:|:---:|:---:|---|:---:|---|---|:---:|
| **1** | **ถ้า** Event LLM Gateway ล่ม, ตอบสนองช้า หรือติด Rate Limit 429 **อาจทำให้** Agent ยื่น Bid ไม่ทันในรอบนั้น (รอบละ 4 นาที) เสียโอกาสทำกำไร | 3 | เทคโนโลยี | 4 | 4 | **16** | HTTP Status 429/500 หรือใช้เวลาตอบกลับเกิน 3.5 วินาที | ทีม Track 3 | ลด Token Context เหลือ < 1,500 tokens, ปิด reasoning_effort, ตั้ง Timeout สั้น | สลับไปใช้ Rule-based Fallback ทันทีอัตโนมัติในรอบนั้น | เปิด |
| **2** | **ถ้า** ข้อผิดพลาด SPEC_MISMATCH เกิดซ้ำกับ Specialty Buyers (เช่น Doi Chaang) **อาจทำให้** ถูกปฏิเสธ Bid สูญเสียโควตาและเวลาในการระบายสินค้า | 3 | กติกา | 3 | 4 | **12** | พบสถานะ Rejected `SPEC_MISMATCH` ใน Trade Log | ทีม Track 3 | ทำ Blacklist หน่วยความจำ จำคู่ (lot, buyer) ที่เคยถูก Reject ไว้ตลอดกาล | สลับ Lot ดังกล่าวไปเสนอขายให้ Commercial Buyers (Nan / CP) แทน | เปิด |
| **3** | **ถ้า** มี Background Process เก่ารันค้างอยู่ (Process Lockout) **อาจทำให้** เกิด `ROUND_CLOSED` หรือ Agent ตัวหลักไม่ได้รับรอบแข่ง | 3 | ระบบ | 3 | 4 | **12** | Error `ROUND_CLOSED` ทันทีหลังเริ่มรอบ หรือรอบเดินเร็วกว่าปกติ | ทีม Track 3 | ตรวจสอบและ Kill Process Python/Terminal ที่ค้างอยู่ทั้งหมดก่อนเริ่มแข่ง | สั่งคำสั่ง `Stop-Process -Force` ผ่าน PowerShell ทันที | เปิด |
| **4** | **ถ้า** ขายกาแฟไม่หมดจนจบรอบ 8 **อาจทำให้** สินค้าคงค้างถูกบังคับขาย Salvage Floor (-20%) จนฉุดคะแนนกำไรสุทธิ | 3 | ธุรกิจ | 3 | 4 | **12** | เข้าสู่รอบ 7 แล้วยังมีสต็อกค้างเกิน 30% ของปริมาณทั้งหมด | ทีม Track 3 | ตั้งค่า Sharper Drop (75% Drop) ในรอบ 7-8 ดิ่งลงมาที่ราคาต่ำกว่าตลาด -15% ถึง -18% | ยอมขายเทสต็อกทั้งหมดในรอบ 8 ที่ราคาเหนือ Floor เล็กน้อย (Floor + 1%) ให้ Commercial Buyers | เปิด |
| **5** | **ถ้า** ราคาที่เสนอขาย Commercial Buyer สูงเกินเพดานที่ยอมรับได้ (`ABOVE_LIMIT`) **อาจทำให้** เสียรอบการขายและระบายสต็อกช้า | 3 | เทคโนโลยี | 3 | 3 | **9** | พบ Rejected `ABOVE_LIMIT` ใน Trade Log | ทีม Track 3 | เพิ่มฟังก์ชัน Dynamic Buyer Ceiling Clamp ในโมดูล Guard ก่อนส่ง Bid | ปรับลด Markup ให้สอดคล้องกับเส้น Regression ทันทีในรอบถัดไป | เปิด |
