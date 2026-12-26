from django.db import models
from django.contrib.auth.models import User
import uuid
from django.utils import timezone  


# -----------------------
# กำหนด location 
#---------------------
class Location(models.Model):
    name = models.CharField(max_length=100)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)

    def __str__(self):
        return self.name
       
# -----------------------
# อาคารเรียน
#---------------------
class Building(models.Model):
    name = models.CharField(max_length=100, unique=True)
    location = models.ForeignKey(Location, on_delete=models.CASCADE, null=True, blank=True, related_name="buildings")
    radius_km = models.FloatField(default=3)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
  
    def __str__(self):
        return self.name

# -----------------------
# ห้องเรียน
#---------------------
class Classroom(models.Model):
    room_number = models.CharField(max_length=50)
    building = models.ForeignKey(Building, on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.building.name} - {self.room_number}"

# -----------------------
# คณะ / ภาควิชา
class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name
        
    class Meta:
        ordering = ['name']
        
# -----------------------
# โปรไฟล์ผู้ใช้ (อาจารย์ / staff)
class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    phone = models.CharField(max_length=20, blank=True, null=True)
    role = models.CharField(max_length=20, choices=[('teacher', 'Teacher'), ('staff', 'Staff'),('director', 'Director'),], blank=True, null=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True)
    telegram_chat_id = models.CharField(max_length=50, blank=True, null=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"

# -----------------------
# นักศึกษา
class Student(models.Model):
    student_id = models.CharField(max_length=20, unique=True)
    full_name = models.CharField(max_length=100)
    email = models.EmailField(blank=True, null=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.student_id} - {self.full_name}"

# -----------------------
# วิชาเรียน
class Subject(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=255)
    teacher = models.ForeignKey(UserProfile, on_delete=models.SET_NULL, null=True, related_name='subjects')

    def __str__(self):
        return f"{self.code} - {self.name}"
# -----------------------
# การลงทะเบียน      
class Enrollment(models.Model):
    SEMESTER_CHOICES = [
    ('1', 'term 1'),
    ('2', 'term 2'),
    ('3', 'summer'),
    ]
    YEAR_CHOICES = [
    ('2569', '2569'),
    ('2570', '2570'),
    ('2571', '2571'),
    ('2572', '2572'),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    semester = models.CharField(max_length=20, choices=SEMESTER_CHOICES, default='1', blank=True, null=True)
    year = models.CharField(max_length=20, choices=YEAR_CHOICES, default='2569', blank=True, null=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'subject', 'semester', 'year'],
                name='unique_student_subject_semester_year'
            )
        ]

    def __str__(self):
        return f"{self.student.full_name} -> {self.subject.name} ({self.semester}/{self.year})"

# -----------------------
# ตารางเรียน / คาบเรียน
class ClassSession(models.Model):
    SEMESTER_CHOICES = [
    ('1', 'term 1'),
    ('2', 'term 2'),
    ('3', 'summer'),
    ]
    YEAR_CHOICES = [
    ('2569', '2569'),
    ('2570', '2570'),
    ('2571', '2571'),
    ('2572', '2572'),
    ]
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    # building field ที่คุณเคยมี สามารถคงไว้หรือเอาออก ถ้าใช้ classroom.building แนะนำเอาออก
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    # ใหม่: session_code (human-friendly) และ qr_token (unique) เพื่อ encode ลง QR
    session_code = models.CharField(max_length=50, unique=True, blank=True, null=True)
    qr_token = models.CharField(max_length=255, unique=True, blank=True, null=True)
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True)
    
    active_from = models.DateTimeField(blank=True, null=True)
    active_until = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # เพิ่ม 2 ฟิลด์นี้
    semester = models.CharField(max_length=20, choices=SEMESTER_CHOICES, default='1', blank=True, null=True )
    year = models.CharField(max_length=20, choices=YEAR_CHOICES, default='2569', blank=True, null=True)

    def __str__(self):
        return f"{self.subject.name} on {self.date} at {self.start_time}"

    def save(self, *args, **kwargs):
        # สร้าง session_code ถ้ายังไม่มี (ตัวอย่าง: SSN-{date}-{random})
        if not self.session_code:
            self.session_code = f"SSN-{self.date.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
        super().save(*args, **kwargs)
  
# -----------------------
# ตารางเวลา 
class Schedule(models.Model):
    SEMESTER_CHOICES = [
    ('1', 'term 1'),
    ('2', 'term 2'),
    ('3', 'summer'),
    ]
    YEAR_CHOICES = [
    ('2569', '2569'),
    ('2570', '2570'),
    ('2571', '2571'),
    ('2572', '2572'),
    ]
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    teacher = models.ForeignKey(UserProfile, on_delete=models.SET_NULL, null=True, blank=True)
    classroom = models.ForeignKey(Classroom, on_delete=models.SET_NULL, null=True, blank=True)

    # วันในสัปดาห์ (Mon=0, Sun=6)
    weekday = models.IntegerField(choices=[
        (0, "Monday"),
        (1, "Tuesday"),
        (2, "Wednesday"),
        (3, "Thursday"),
        (4, "Friday"),
        (5, "Saturday"),
        (6, "Sunday"),
    ])

    start_time = models.TimeField()
    end_time = models.TimeField()

    # เทอม/ภาคเรียน
    semester = models.CharField(max_length=20, choices=SEMESTER_CHOICES, default='1', blank=True, null=True )
    year = models.CharField(max_length=20, choices=YEAR_CHOICES, default='2569', blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.subject.name} ({self.weekday}) {self.start_time}-{self.end_time}"
 
# -----------------------
# Log การเช็คชื่อ (นักศึกษา)
class AttendanceLog(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    class_session = models.ForeignKey(ClassSession, on_delete=models.CASCADE)
    checkin_time = models.DateTimeField(auto_now_add=True)
    att_latitude = models.FloatField(null=True, blank=True) # GPS ของนักเรียนขณะ Check-in
    att_longitude = models.FloatField(null=True, blank=True)
    building = models.ForeignKey(Building, on_delete=models.SET_NULL, null=True, blank=True, related_name="attendancelogs")# อาคารที่นักเรียน Check-in
    status = models.CharField(max_length=20, choices=[('on_time', 'On Time'), ('late', 'Late'),('absent', 'Absent')])
    remark = models.TextField(blank=True, null=True)
    
    def get_local_checkin_time(self):
            return timezone.localtime(self.checkin_time)

    def __str__(self):
        return f"{self.student.full_name} - {self.class_session} at {self.checkin_time}"

# -----------------------
# Log การใช้งานระบบ (ผู้ใช้)
class UserLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    action = models.CharField(max_length=255)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.action} – {self.timestamp}"