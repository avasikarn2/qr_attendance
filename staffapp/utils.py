import uuid
import qrcode

from io import BytesIO
from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils import timezone
import math
from math import radians, cos, sin, sqrt, atan2

def haversine(lat1, lon1, lat2, lon2):
    R = 6371  # รัศมีโลก (km)
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c
    
def generate_qr_for_session(session, base_url):

    # สร้าง Token หากยังไม่มี
    if not session.qr_token:
        session.qr_token = uuid.uuid4().hex
        session.save(update_fields=['qr_token'])

    # สร้าง Scan URL
    scan_path = reverse(
        'scan_qr',
        kwargs={'token': session.qr_token}
    )

    scan_url = f"{base_url.rstrip('/')}{scan_path}"

    # Generate QR
    qr = qrcode.make(scan_url)

    buffer = BytesIO()
    qr.save(buffer, format='PNG')

    filename = (
        f"session_{session.id}_"
        f"{timezone.now().strftime('%Y%m%d%H%M%S')}.png"
    )

    session.qr_code.save(
        filename,
        ContentFile(buffer.getvalue()),
        save=True
    )

    return scan_url