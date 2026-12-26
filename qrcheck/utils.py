# qrcheck/utils.py
import qrcode
from io import BytesIO
from django.core.files.base import ContentFile
from urllib.parse import urlencode
from django.conf import settings
import uuid
from .models import ClassSession

from math import radians, cos, sin, sqrt, atan2

def haversine(lat1, lon1, lat2, lon2):
    R = 6371  # รัศมีโลก (km)
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

def generate_qr_for_session(session: ClassSession, base_url: str):
    """
    สร้าง qr_token (ถ้ายังไม่มี), สร้าง QR image ที่ encode เป็น URL
    base_url เช่น: https://your-domain.com/attendance/checkin/
    """
    # สร้าง qr_token ถ้ายังไม่มี
    if not session.qr_token:
        session.qr_token = uuid.uuid4().hex

    # URL ที่เราจะ encode ลงใน QR
    params = {'token': session.qr_token}
    url = f"{base_url}?{urlencode(params)}"

    # สร้าง QR
    qr = qrcode.QRCode(version=2, box_size=8, border=4)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    # แปลงเป็นไฟล์และบันทึกลง ImageField
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    file_name = f"session_{session.id}_{session.qr_token[:8]}.png"
    django_file = ContentFile(buffer.read(), name=file_name)

    session.qr_code.save(file_name, django_file, save=False)
    session.save()
    return session.qr_code.url