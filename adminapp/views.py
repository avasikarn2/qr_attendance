from django.shortcuts import render
from django.contrib.auth.decorators import login_required, user_passes_test

from qrcheck.models import UserProfile
from .services import build_director_dashboard

from datetime import datetime

from django.http import HttpResponse

from django.views.decorators.http import require_GET

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from qrcheck.models import UserProfile
from .services import build_director_dashboard

def is_director(user):

    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return UserProfile.objects.filter(
        user=user,
        role='director'
    ).exists()


@login_required
@user_passes_test(is_director, login_url='login')
def director_dashboard(request):

    context = build_director_dashboard(request.GET)

    return render(
        request,
        'director_dashboard.html',
        context
    )
@login_required
@user_passes_test(is_director, login_url='login')
@require_GET
def director_export_excel(request):

    # ใช้ตัวกรองเดียวกับ Director Dashboard
    data = build_director_dashboard(request.GET)

    wb = Workbook()

    # สีและรูปแบบ
    header_fill = PatternFill(
        fill_type='solid',
        fgColor='237A57'
    )

    header_font = Font(
        bold=True,
        color='FFFFFF',
        size=11
    )

    title_font = Font(
        bold=True,
        size=16,
        color='237A57'
    )

    subtitle_font = Font(
        italic=True,
        color='666666',
        size=10
    )

    thin_border = Border(
        bottom=Side(style='thin', color='DDDDDD')
    )

    def setup_sheet(ws, title, headers):
        ws.sheet_view.showGridLines = False
        ws.merge_cells(
            start_row=1,
            start_column=1,
            end_row=1,
            end_column=len(headers)
        )

        cell = ws.cell(row=1, column=1, value=title)
        cell.font = title_font
        cell.alignment = Alignment(vertical='center')

        ws.row_dimensions[1].height = 30

        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=3, column=col, value=header)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(
                horizontal='center',
                vertical='center',
                wrap_text=True
            )

        ws.row_dimensions[3].height = 28
        ws.freeze_panes = 'A4'
        ws.auto_filter.ref = (
            f"A3:{get_column_letter(len(headers))}3"
        )

    def finish_sheet(ws):
        for row in ws.iter_rows(min_row=4):
            for cell in row:
                cell.border = thin_border
                cell.alignment = Alignment(
                    vertical='center',
                    wrap_text=True
                )

        for column_cells in ws.columns:
            column_letter = get_column_letter(
                column_cells[0].column
            )

            max_length = 0

            for cell in column_cells:
                if cell.value is not None:
                    max_length = max(
                        max_length,
                        len(str(cell.value))
                    )

            ws.column_dimensions[column_letter].width = min(
                max(max_length + 3, 14),
                40
            )

    def write_rows(ws, rows):
        for row in rows:
            ws.append(row)

    # ==================================================
    # SHEET 1: EXECUTIVE SUMMARY
    # ==================================================

    ws = wb.active
    ws.title = 'Executive Summary'

    summary_rows = [
        ['Report Date', datetime.now().strftime('%d/%m/%Y %H:%M')],
        ['Semester', request.GET.get('semester') or 'All'],
        ['Academic Year', request.GET.get('year') or 'All'],
        ['Start Date', request.GET.get('start_date') or 'All'],
        ['End Date', request.GET.get('end_date') or 'All'],
        [],
        ['EXECUTIVE OVERVIEW', 'VALUE'],
        ['Total Students', data.get('total_students', 0)],
        ['Total Teachers', data.get('total_teachers', 0)],
        ['Total Subjects', data.get('total_subjects', 0)],
        ['Total Sessions', data.get('total_sessions', 0)],
        ['Expected Attendance', data.get('expected_total', 0)],
        ['Checked In', data.get('checked_total', 0)],
        ['On Time', data.get('on_time_total', 0)],
        ['Late', data.get('late_total', 0)],
        ['Absent', data.get('absent_total', 0)],
        ['Attendance Rate (%)', data.get('attendance_rate', 0)],
    ]

    for row in summary_rows:
        ws.append(row)

    ws['A1'].font = title_font
    ws['A7'].font = header_font
    ws['B7'].font = header_font
    ws['A7'].fill = header_fill
    ws['B7'].fill = header_fill

    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 28
    ws.column_dimensions['B'].width = 25
    ws.freeze_panes = 'A8'

    # ==================================================
    # SHEET 2: MONTHLY ANALYTICS
    # ==================================================

    ws = wb.create_sheet('Monthly Analytics')

    headers = [
        'Month',
        'Sessions',
        'Expected',
        'Checked',
        'Absent',
        'Attendance Rate (%)',
    ]

    setup_sheet(ws, 'Monthly Attendance Analytics', headers)

    for item in data.get('monthly_report', []):
        write_rows(ws, [[
            item.get('label', item.get('month', '')),
            item.get('sessions', 0),
            item.get('expected', 0),
            item.get('checked', 0),
            item.get('absent', 0),
            item.get('rate', 0),
        ]])

    finish_sheet(ws)

    # ==================================================
    # SHEET 3: ATTENDANCE RANKING
    # ==================================================

    ws = wb.create_sheet('Attendance Ranking')

    headers = [
        'Ranking Type',
        'Subject Code',
        'Subject',
        'Teacher',
        'Sessions',
        'Expected',
        'Checked',
        'Absent',
        'Attendance Rate (%)',
    ]

    setup_sheet(ws, 'Subject Attendance Ranking', headers)

    for ranking_type, key in [
        ('Top 5', 'top_subjects'),
        ('Bottom 5', 'bottom_subjects'),
    ]:
        for item in data.get(key, []):
            ws.append([
                ranking_type,
                item.get('code', ''),
                item.get('name', ''),
                item.get('teacher', ''),
                item.get('sessions', 0),
                item.get('expected', 0),
                item.get('checked', 0),
                item.get('absent', 0),
                item.get('rate', 0),
            ])

    finish_sheet(ws)

    # ==================================================
    # SHEET 4: TEACHER PERFORMANCE
    # ==================================================

    ws = wb.create_sheet('Teacher Performance')

    headers = [
        'Teacher',
        'Username',
        'Sessions',
        'Subjects',
        'Expected',
        'Checked',
        'Absent',
        'Attendance Rate (%)',
        'Sessions With Check-in',
        'Sessions Without Check-in',
        'Check-in Activity (%)',
    ]

    setup_sheet(ws, 'Teacher Performance Analytics', headers)

    for item in data.get('teacher_performance', []):
        ws.append([
            item.get('name', ''),
            item.get('username', ''),
            item.get('sessions', 0),
            item.get('subjects', 0),
            item.get('expected', 0),
            item.get('checked', 0),
            item.get('absent', 0),
            item.get('attendance_rate', 0),
            item.get('sessions_with_checkin', 0),
            item.get('sessions_without_checkin', 0),
            item.get('checkin_session_rate', 0),
        ])

    finish_sheet(ws)

    # ==================================================
    # SHEET 5: SUBJECT REPORT
    # ==================================================

    ws = wb.create_sheet('Subject Report')

    headers = [
        'Subject',
        'Sessions',
        'Expected',
        'Checked',
        'Absent',
        'Attendance Rate (%)',
    ]

    setup_sheet(ws, 'Attendance by Subject', headers)

    for item in data.get('subject_report', []):
        ws.append([
            item.get('name', ''),
            item.get('sessions', 0),
            item.get('expected', 0),
            item.get('checked', 0),
            item.get('absent', 0),
            item.get('rate', 0),
        ])

    finish_sheet(ws)
    
    if ws.max_row >= 3:
        ws.auto_filter.ref = f"A3:{get_column_letter(ws.max_column)}{ws.max_row}"
    # ==================================================
    # RESPONSE: DOWNLOAD EXCEL
    # ==================================================

    filename = (
        'Director_Executive_Report_'
        + datetime.now().strftime('%Y%m%d_%H%M%S')
        + '.xlsx'
    )

    response = HttpResponse(
        content_type=(
            'application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet'
        )
    )

    response['Content-Disposition'] = (
        f'attachment; filename="{filename}"'
    )

    wb.save(response)

    return response
# pdf ################

@login_required
@user_passes_test(is_director, login_url='login')
@require_GET
def director_export_pdf(request):
    from io import BytesIO
    from pathlib import Path
    from html import escape

    from django.conf import settings
    from django.http import HttpResponse
    from django.utils import timezone

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table,
        TableStyle, PageBreak, KeepTogether
    )

    # ใช้ข้อมูลชุดเดียวกับ Dashboard และ Excel
    data = build_director_dashboard(request.GET)

    # -------------------------------------------------
    # Register Thai fonts
    # -------------------------------------------------
    font_dir = Path(settings.BASE_DIR) / 'static' / 'fonts'
    regular_font = font_dir / 'NotoSansThai-Regular.ttf'
    bold_font = font_dir / 'NotoSansThai-Bold.ttf'

    if not regular_font.exists() or not bold_font.exists():
        return HttpResponse(
            'ไม่พบไฟล์ฟอนต์ภาษาไทย กรุณาตรวจสอบ static/fonts/',
            status=500,
            content_type='text/plain; charset=utf-8'
        )

    if 'NotoThai' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('NotoThai', str(regular_font)))
    if 'NotoThai-Bold' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('NotoThai-Bold', str(bold_font)))

    # -------------------------------------------------
    # PDF document
    # -------------------------------------------------
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=19 * mm,
        bottomMargin=17 * mm,
        title='Director Executive Report',
        author='โรงเรียนพุทธิโศภณ'
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name='ThaiTitle',
        fontName='NotoThai-Bold',
        fontSize=23,
        leading=34,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#176B45'),
        spaceAfter=8
    ))

    styles.add(ParagraphStyle(
        name='ThaiSubtitle',
        fontName='NotoThai',
        fontSize=12,
        leading=20,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#52616B')
    ))

    styles.add(ParagraphStyle(
        name='ThaiHeading',
        fontName='NotoThai-Bold',
        fontSize=15,
        leading=23,
        textColor=colors.HexColor('#176B45'),
        spaceBefore=8,
        spaceAfter=9
    ))

    styles.add(ParagraphStyle(
        name='ThaiBody',
        fontName='NotoThai',
        fontSize=9,
        leading=15
    ))

    styles.add(ParagraphStyle(
        name='ThaiSmall',
        fontName='NotoThai',
        fontSize=8,
        leading=12
    ))

    styles.add(ParagraphStyle(
        name='ThaiCell',
        fontName='NotoThai',
        fontSize=8,
        leading=12
    ))

    styles.add(ParagraphStyle(
        name='ThaiCellBold',
        fontName='NotoThai-Bold',
        fontSize=8,
        leading=12
    ))

    def p(value, style='ThaiCell'):
        """แปลงข้อมูลเป็น Paragraph พร้อม escape HTML"""
        if value is None or value == '':
            value = '-'
        return Paragraph(escape(str(value)), styles[style])

    def number(value):
        return f'{int(value or 0):,}'

    def percent(value):
        return f'{float(value or 0):.2f}%'

    def make_table(rows, widths=None, header=True):
        table = Table(
            rows,
            colWidths=widths,
            repeatRows=1 if header else 0,
            hAlign='LEFT'
        )

        commands = [
            ('FONTNAME', (0, 0), (-1, -1), 'NotoThai'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('LEADING', (0, 0), (-1, -1), 12),
            ('GRID', (0, 0), (-1, -1), 0.35, colors.HexColor('#DCE5E1')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]

        if header:
            commands += [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#176B45')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'NotoThai-Bold'),
            ]

        for row_index in range(1 if header else 0, len(rows)):
            if row_index % 2 == 0:
                commands.append((
                    'BACKGROUND',
                    (0, row_index), (-1, row_index),
                    colors.HexColor('#F3F8F5')
                ))

        table.setStyle(TableStyle(commands))
        return table

    # -------------------------------------------------
    # Header / Footer
    # -------------------------------------------------
    def page_decor(canvas, document):
        canvas.saveState()
        page_width, page_height = landscape(A4)

        canvas.setStrokeColor(colors.HexColor('#DCE5E1'))
        canvas.line(
            15 * mm, page_height - 12 * mm,
            page_width - 15 * mm, page_height - 12 * mm
        )

        canvas.setFont('NotoThai', 8)
        canvas.setFillColor(colors.HexColor('#64748B'))
        canvas.drawString(
            15 * mm, 9 * mm,
            'โรงเรียนพุทธิโศภณ | Director Executive Report'
        )
        canvas.drawRightString(
            page_width - 15 * mm, 9 * mm,
            f'หน้า {document.page}'
        )
        canvas.restoreState()

    story = []

    # -------------------------------------------------
    # COVER PAGE
    # -------------------------------------------------
    story.append(Spacer(1, 28 * mm))
    story.append(Paragraph(
        'มหาวิทยาลัยปทุมธานี',
        styles['ThaiTitle']
    ))
    story.append(Paragraph(
        'DIRECTOR EXECUTIVE REPORT',
        styles['ThaiTitle']
    ))
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        'รายงานสรุปผลการดำเนินงานและสถิติการเข้าเรียน',
        styles['ThaiSubtitle']
    ))
    story.append(Spacer(1, 20 * mm))

    filter_text = []
    filters = data.get('filters', {})

    for key, label in [
        ('semester', 'ภาคเรียน'),
        ('year', 'ปีการศึกษา'),
        ('start_date', 'ตั้งแต่วันที่'),
        ('end_date', 'ถึงวันที่'),
    ]:
        value = filters.get(key)
        if value:
            filter_text.append(f'{label}: {value}')

    story.append(Paragraph(
        escape(' | '.join(filter_text) if filter_text else 'ช่วงข้อมูล: ทั้งหมด'),
        styles['ThaiSubtitle']
    ))
    story.append(Spacer(1, 12 * mm))
    story.append(Paragraph(
        f'จัดทำรายงานวันที่ {timezone.localtime().strftime("%d/%m/%Y %H:%M:%S")}',
        styles['ThaiSubtitle']
    ))

    story.append(PageBreak())

    # -------------------------------------------------
    # 1. EXECUTIVE SUMMARY
    # -------------------------------------------------
    story.append(Paragraph('1. Executive Summary', styles['ThaiHeading']))

    summary_rows = [
        [p('รายการ', 'ThaiCellBold'), p('จำนวน', 'ThaiCellBold')],
        [p('นักเรียนทั้งหมด'), p(number(data.get('total_students')))],
        [p('ครูผู้สอนทั้งหมด'), p(number(data.get('total_teachers')))],
        [p('รายวิชาทั้งหมด'), p(number(data.get('total_subjects')))],
        [p('คาบเรียนตามตัวกรอง'), p(number(data.get('total_sessions')))],
        [p('จำนวนนักเรียนที่ควรเข้าเรียน'), p(number(data.get('expected_total')))],
        [p('เข้าเรียนแล้ว'), p(number(data.get('checked_total')))],
        [p('เข้าเรียนตรงเวลา'), p(number(data.get('on_time_total')))],
        [p('เข้าเรียนสาย'), p(number(data.get('late_total')))],
        [p('ขาดเรียน'), p(number(data.get('absent_total')))],
        [p('อัตราการเข้าเรียน'), p(percent(data.get('attendance_rate')))],
    ]

    story.append(make_table(summary_rows, [100 * mm, 55 * mm]))
    story.append(Spacer(1, 8 * mm))

    # Today's overview
    today = data.get('today_stats', {})
    story.append(Paragraph('สถิติการเข้าเรียนวันนี้', styles['ThaiHeading']))

    today_rows = [
        [p('รายการ', 'ThaiCellBold'), p('จำนวน', 'ThaiCellBold')],
        [p('คาบเรียนวันนี้'), p(number(today.get('sessions')))],
        [p('คาบที่มีการเช็กชื่อแล้ว'), p(number(today.get('checked_sessions')))],
        [p('คาบที่ยังไม่มีการเช็กชื่อ'), p(number(today.get('pending_sessions')))],
        [p('นักเรียนที่เช็กชื่อวันนี้'), p(number(today.get('students_checked')))],
    ]
    story.append(make_table(today_rows, [100 * mm, 55 * mm]))

    story.append(PageBreak())

    # -------------------------------------------------
    # 2. MONTHLY ANALYTICS
    # -------------------------------------------------
    story.append(Paragraph('2. Monthly Attendance Analytics', styles['ThaiHeading']))

    monthly = data.get('monthly_report', [])

    monthly_rows = [[
        p('เดือน', 'ThaiCellBold'),
        p('คาบเรียน', 'ThaiCellBold'),
        p('ควรเข้าเรียน', 'ThaiCellBold'),
        p('เข้าเรียน', 'ThaiCellBold'),
        p('ขาดเรียน', 'ThaiCellBold'),
        p('อัตราเข้าเรียน', 'ThaiCellBold'),
    ]]

    for item in monthly:
        monthly_rows.append([
            p(item.get('label')),
            p(number(item.get('sessions'))),
            p(number(item.get('expected'))),
            p(number(item.get('checked'))),
            p(number(item.get('absent'))),
            p(percent(item.get('rate'))),
        ])

    if len(monthly_rows) == 1:
        monthly_rows.append([p('ไม่มีข้อมูล') for _ in range(6)])

    story.append(make_table(
        monthly_rows,
        [35 * mm, 30 * mm, 35 * mm, 30 * mm, 30 * mm, 35 * mm]
    ))

    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        'หมายเหตุ: อัตราการเข้าเรียนคำนวณจากจำนวนครั้งที่เข้าเรียน '
        'เทียบกับจำนวนครั้งที่ควรเข้าเรียนในคาบเรียนที่อยู่ในตัวกรอง',
        styles['ThaiSmall']
    ))

    story.append(PageBreak())

    # -------------------------------------------------
    # 3. ATTENDANCE RANKING
    # -------------------------------------------------
    story.append(Paragraph('3. Attendance Ranking', styles['ThaiHeading']))

    def ranking_table(title, items):
        rows = [[
            p('อันดับ', 'ThaiCellBold'),
            p('รหัสวิชา', 'ThaiCellBold'),
            p('รายวิชา', 'ThaiCellBold'),
            p('ครูผู้สอน', 'ThaiCellBold'),
            p('คาบเรียน', 'ThaiCellBold'),
            p('เข้าเรียน / ควรเข้า', 'ThaiCellBold'),
            p('อัตราเข้าเรียน', 'ThaiCellBold'),
        ]]

        for index, item in enumerate(items, 1):
            rows.append([
                p(index),
                p(item.get('code')),
                p(item.get('name')),
                p(item.get('teacher')),
                p(number(item.get('sessions'))),
                p(
                    f"{number(item.get('checked'))} / "
                    f"{number(item.get('expected'))}"
                ),
                p(percent(item.get('rate'))),
            ])

        if len(rows) == 1:
            rows.append([p('ไม่มีข้อมูล') for _ in range(7)])

        return [
            Paragraph(title, styles['ThaiHeading']),
            make_table(rows, [
                17 * mm, 25 * mm, 65 * mm, 55 * mm,
                23 * mm, 38 * mm, 30 * mm
            ]),
            Spacer(1, 6 * mm)
        ]

    story.extend(ranking_table(
        'Top 5 – รายวิชาที่มีอัตราเข้าเรียนสูงสุด',
        data.get('top_subjects', [])
    ))

    story.extend(ranking_table(
        'Bottom 5 – รายวิชาที่มีอัตราเข้าเรียนต่ำสุด',
        data.get('bottom_subjects', [])
    ))

    story.append(PageBreak())

    # -------------------------------------------------
    # 4. TEACHER PERFORMANCE
    # -------------------------------------------------
    story.append(Paragraph('4. Teacher Performance Analytics', styles['ThaiHeading']))

    teacher_rows = [[
        p('ครูผู้สอน', 'ThaiCellBold'),
        p('Username', 'ThaiCellBold'),
        p('คาบเรียน', 'ThaiCellBold'),
        p('รายวิชา', 'ThaiCellBold'),
        p('ควรเข้าเรียน', 'ThaiCellBold'),
        p('เข้าเรียน', 'ThaiCellBold'),
        p('ขาดเรียน', 'ThaiCellBold'),
        p('อัตราเข้าเรียน', 'ThaiCellBold'),
        p('Check-in Activity', 'ThaiCellBold'),
    ]]

    for item in data.get('teacher_performance', []):
        teacher_rows.append([
            p(item.get('name')),
            p(item.get('username')),
            p(number(item.get('sessions'))),
            p(number(item.get('subjects'))),
            p(number(item.get('expected'))),
            p(number(item.get('checked'))),
            p(number(item.get('absent'))),
            p(percent(item.get('attendance_rate'))),
            p(percent(item.get('checkin_session_rate'))),
        ])

    if len(teacher_rows) == 1:
        teacher_rows.append([p('ไม่มีข้อมูล') for _ in range(9)])

    story.append(make_table(teacher_rows, [
        42 * mm, 30 * mm, 20 * mm, 20 * mm, 25 * mm,
        22 * mm, 22 * mm, 30 * mm, 35 * mm
    ]))

    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph(
        'คำอธิบาย: Attendance Rate คืออัตราการเข้าเรียนของนักเรียน '
        'ในคาบเรียนของครู ส่วน Check-in Activity คือสัดส่วนคาบเรียน '
        'ที่มีรายการเช็กชื่ออย่างน้อยหนึ่งรายการ',
        styles['ThaiSmall']
    ))

    # -------------------------------------------------
    # 5. SUBJECT REPORT
    # -------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph('5. Subject Attendance Report', styles['ThaiHeading']))

    subject_rows = [[
        p('รายวิชา', 'ThaiCellBold'),
        p('คาบเรียน', 'ThaiCellBold'),
        p('ควรเข้าเรียน', 'ThaiCellBold'),
        p('เข้าเรียน', 'ThaiCellBold'),
        p('ขาดเรียน', 'ThaiCellBold'),
        p('อัตราเข้าเรียน', 'ThaiCellBold'),
    ]]

    for item in data.get('subject_report', []):
        subject_rows.append([
            p(f"{item.get('code', '')} - {item.get('name', '')}"),
            p(number(item.get('sessions'))),
            p(number(item.get('expected'))),
            p(number(item.get('checked'))),
            p(number(item.get('absent'))),
            p(percent(item.get('rate'))),
        ])

    if len(subject_rows) == 1:
        subject_rows.append([p('ไม่มีข้อมูล') for _ in range(6)])

    story.append(make_table(subject_rows, [
        85 * mm, 28 * mm, 35 * mm, 30 * mm, 30 * mm, 35 * mm
    ]))

    # Build PDF
    doc.build(
        story,
        onFirstPage=page_decor,
        onLaterPages=page_decor
    )

    pdf = buffer.getvalue()
    buffer.close()

    filename = (
        f"Director_Executive_Report_"
        f"{timezone.localtime().strftime('%Y%m%d_%H%M%S')}.pdf"
    )

    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
