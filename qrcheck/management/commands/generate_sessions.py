
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from qrcheck.models import Schedule, ClassSession
from qrcheck.utils import generate_qr_for_session

from datetime import timedelta
import uuid


class Command(BaseCommand):

    help = 'Generate ClassSession from Schedule automatically with QR Codes'

    def add_arguments(self, parser):

        parser.add_argument(
            '--weeks',
            type=int,
            default=4,
            help='Number of weeks ahead to generate'
        )

        parser.add_argument(
            '--base-url',
            type=str,
            required=True,
            help='Base URL of the website'
        )

    def handle(self, *args, **options):

        weeks = options['weeks']
        base_url = options['base_url'].rstrip('/')

        if weeks < 1:
            self.stdout.write(
                self.style.ERROR('Weeks must be at least 1')
            )
            return

        today = timezone.localdate()
        end_date = today + timedelta(weeks=weeks)

        created_sessions = 0
        skipped_schedules = 0
        skipped_sessions = 0

        schedules = Schedule.objects.select_related(
            'subject',
            'teacher',
            'teacher__user',
            'classroom',
            'classroom__building'
        ).all()

        for schedule in schedules:

            if not schedule.semester or not schedule.year:
                skipped_schedules += 1
                continue

            current = today

            while current <= end_date:

                if current.weekday() == schedule.weekday:

                    exists = ClassSession.objects.filter(
                        subject=schedule.subject,
                        classroom=schedule.classroom,
                        date=current,
                        start_time=schedule.start_time,
                        end_time=schedule.end_time,
                        semester=schedule.semester,
                        year=schedule.year
                    ).exists()

                    if exists:
                        skipped_sessions += 1

                    else:
                        try:
                            with transaction.atomic():

                                session = ClassSession.objects.create(
                                    subject=schedule.subject,
                                    classroom=schedule.classroom,
                                    user=(
                                        schedule.teacher.user
                                        if schedule.teacher else None
                                    ),
                                    date=current,
                                    start_time=schedule.start_time,
                                    end_time=schedule.end_time,
                                    semester=schedule.semester,
                                    year=schedule.year,
                                    qr_token=uuid.uuid4().hex,
                                )

                                scan_url = generate_qr_for_session(
                                    session,
                                    base_url
                                )

                            created_sessions += 1

                            self.stdout.write(
                                self.style.SUCCESS(
                                    f'Created: {schedule.subject.name} '
                                    f'{current} {schedule.start_time}'
                                )
                            )

                        except Exception as e:

                            self.stdout.write(
                                self.style.ERROR(
                                    f'Failed: {schedule.subject.name} '
                                    f'{current} - {str(e)}'
                                )
                            )

                current += timedelta(days=1)

        self.stdout.write('')

        self.stdout.write(
            self.style.SUCCESS(
                f'Generated: {created_sessions} ClassSession(s)'
            )
        )

        self.stdout.write(
            self.style.WARNING(
                f'Skipped duplicate sessions: {skipped_sessions}'
            )
        )

        self.stdout.write(
            self.style.WARNING(
                f'Skipped schedules (missing semester/year): '
                f'{skipped_schedules}'
            )
        )
