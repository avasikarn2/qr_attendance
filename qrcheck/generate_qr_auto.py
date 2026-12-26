import os
import django
from datetime import date, timedelta

# ---------------------------
# ตั้งค่า Django environment
# ---------------------------
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qr_attendance.settings")
django.setup()

from qrcheck.models import Schedule, ClassSession
from qrcheck.utils import generate_qr_for_session

# ---------------------------
# Config
# ---------------------------
BASE_URL = "https://your-domain.com/attendance/checkin/"
WEEKS_AHEAD = 4

today = date.today()
end_date = today + timedelta(weeks=WEEKS_AHEAD)

created_sessions = 0

# ---------------------------
# Loop สร้าง ClassSession + QR
# ---------------------------
for schedule in Schedule.objects.all():
    current = today
    while current <= end_date:
        if current.weekday() == schedule.weekday:
            # ตรวจว่ามี session ในวันนั้นแล้วหรือยัง
            exists = ClassSession.objects.filter(
                subject=schedule.subject,
                classroom=schedule.classroom,
                date=current,
                start_time=schedule.start_time
            ).exists()
            if not exists:
                session = ClassSession.objects.create(
                    subject=schedule.subject,
                    classroom=schedule.classroom,
                    user=schedule.teacher.user if schedule.teacher else None,
                    date=current,
                    start_time=schedule.start_time,
                    end_time=schedule.end_time,
                )
                generate_qr_for_session(session, BASE_URL)
                created_sessions += 1
        current += timedelta(days=1)

print(f"Generated {created_sessions} ClassSession(s) with QR Codes")