# qrcheck/management/commands/generate_sessions.py
from django.core.management.base import BaseCommand
from attendance_app.models import Schedule, ClassSession
from attendance_app.utils import generate_qr_for_session
from datetime import date, timedelta

class Command(BaseCommand):
    help = 'Generate ClassSession from Schedule automatically with QR Codes'

    def add_arguments(self, parser):
        parser.add_argument('--weeks', type=int, default=4, help='Number of weeks ahead to generate')

    def handle(self, *args, **options):
        weeks = options['weeks']
        today = date.today()
        end_date = today + timedelta(weeks=weeks)
        base_url = 'https://your-domain.com/attendance/checkin/'

        created_sessions = 0

        for schedule in Schedule.objects.all():
            current = today
            while current <= end_date:
                if current.weekday() == schedule.weekday:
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
                        generate_qr_for_session(session, base_url)
                        created_sessions += 1
                current += timedelta(days=1)

        self.stdout.write(self.style.SUCCESS(f'Generated {created_sessions} ClassSession(s) with QR Codes'))