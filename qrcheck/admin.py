from django.contrib import admin
from .models import Department, Building, Student, Classroom, Subject
from .models import AttendanceLog, UserLog, UserProfile, Enrollment, ClassSession, Schedule, Location


admin.site.register(Location)
admin.site.register(Department)
admin.site.register(Building)
admin.site.register(Classroom)
admin.site.register(Subject)
admin.site.register(Student)

admin.site.register(UserProfile)
admin.site.register( Enrollment)
admin.site.register(Schedule)
admin.site.register(AttendanceLog)
admin.site.register(ClassSession)