"""
📥 excel_report — ساخت فایل اکسل کامل دیتابیس.

این منطق قبلاً فقط داخل admin.py (دکمه پنل ربات) بود و سمت web
هیچ\u200cوقت مصرف نمی\u200cشد. حالا به\u200cصورت ماژول مشترک است تا هر دو کانال
(پنل ربات + درخواست از مینی\u200cاپ از طریق صف bot_notifications)
به یک خروجی یکسان برسند.

⚡ A2 (AUDIT): ساخت Workbook +wb.save() یک کارِ CPU/disk سنگین است و
روی event loop ربات (با ~۱۰۰ کاربر زنده) می\u200cنشیند. خواندنِ DB آسنکرون
همان\u200cجا می\u200cماند؛ فقط مرحلهٔ ساخت فایل به asyncio.to_thread می\u200cرود.
"""
import asyncio
import io
import logging
from datetime import datetime

from backend.database.database import db
from backend.bot.utils import fmt_jalali_dt
from backend.core.time_utils import now_tehran

logger = logging.getLogger(__name__)


def _build_workbook_sync(users: list, tickets: list, questions: list) -> io.BytesIO:
    """ساخت کامل workbook — فقط از داخل asyncio.to_thread صدا زده شود."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    header_fill = PatternFill(
        start_color='1F4E78', end_color='1F4E78', fill_type='solid')
    header_font = Font(color='FFFFFF', bold=True)

    # ── شیت کاربران ──
    ws = wb.active
    ws.title = 'کاربران'
    headers = ['آیدی', 'نام', 'شماره دانشجویی', 'گروه', 'ورودی', 'یوزرنیم',
               'وضعیت', 'تاریخ ثبت\u200cنام', 'تعداد پاسخ', 'پاسخ صحیح']
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    for u in users:
        ws.append([
            u.get('user_id', ''), u.get('name', ''),
            u.get('student_id', '') or '—',
            u.get('group', ''), u.get('intake', '') or '—',
            u.get('username', '') or '—',
            'تأییدشده' if u.get('approved') else 'در انتظار',
            fmt_jalali_dt(u.get('registered_at', ''), with_time=False),
            u.get('total_answers', 0), u.get('correct_answers', 0),
        ])

    # ── شیت تیکت\u200cها ──
    ws2 = wb.create_sheet('تیکت\u200cها')
    headers2 = ['شماره تیکت', 'کاربر', 'موضوع', 'وضعیت', 'تاریخ ثبت']
    ws2.append(headers2)
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    for t in tickets:
        ws2.append([
            t.get('ticket_id', ''), t.get('user_name', ''), t.get('subject', ''),
            'باز' if t.get('status') == 'open' else 'بسته',
            fmt_jalali_dt(t.get('created_at', ''), with_time=False),
        ])

    # ── شیت بانک سؤال ──
    ws3 = wb.create_sheet('بانک سوال')
    headers3 = ['درس', 'مبحث', 'سختی', 'تعداد پاسخ', 'پاسخ صحیح', 'وضعیت تأیید']
    ws3.append(headers3)
    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
    for q in questions:
        ws3.append([
            q.get('lesson', ''), q.get('topic', ''), q.get('difficulty', ''),
            q.get('attempt_count', 0), q.get('correct_count', 0),
            'تأییدشده' if q.get('approved') else 'در انتظار',
        ])

    # عرض خودکار ستون\u200cها
    for sheet in wb.worksheets:
        for col in sheet.columns:
            max_len = max(
                (len(str(c.value)) for c in col if c.value is not None),
                default=10)
            sheet.column_dimensions[col[0].column_letter].width = min(max_len + 3, 35)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


async def build_database_excel():
    """خروجی کامل دیتابیس (کاربران، تیکت\u200cها، بانک سؤال) با سه شیت.

    برمی\u200cگرداند: (buffer, filename, caption, counts_dict)
    """
    # مرحلهٔ DB آسنکرون است؛擬似-blind awaitها پشت سر هم (نه N+1) are fine.
    users, tickets, questions = await asyncio.gather(
        db.all_users(approved_only=False),
        db.tickets.find({}).sort('created_at', -1).to_list(2000),
        db.questions.find({}).to_list(5000),
    )

    # مرحلهٔ سنگینِ CPU/disk خارج از event loop
    buf = await asyncio.to_thread(_build_workbook_sync, users, tickets, questions)

    fname = f"humsyar_export_{now_tehran().strftime('%Y%m%d_%H%M')}.xlsx"
    caption = (f"📥 <b>خروجی کامل دیتابیس</b>\n"
               f"👥 {len(users)} کاربر | 🎫 {len(tickets)} تیکت | "
               f"🧪 {len(questions)} سوال")
    counts = {
        "users": len(users),
        "tickets": len(tickets),
        "questions": len(questions),
    }
    return buf, fname, caption, counts
