"""
Seed realistic sample engineering college data for testing and demonstration.
Safe to run multiple times (idempotent).

Usage:
    python manage.py seed_sample_data
"""

from datetime import date, timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from academics.models import AcademicClass, CollegeSettings, Department, Subject, log_audit
from assessments.models import Assessment, InternalMark, MarkChangeHistory
from attendance.models import AttendanceRecord, AttendanceSession
from staff.models import ClassInchargeAssignment, StaffProfile, SubjectHandlerAssignment
from students.models import StudentProfile, StudentSubjectEnrollment


class Command(BaseCommand):
    help = 'Populate realistic sample engineering college data for testing all dashboards.'

    @transaction.atomic
    def handle(self, *args, **options):
        settings_obj = CollegeSettings.get_settings()
        acad_year = settings_obj.academic_year

        # 1. Admin Account
        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@college.edu',
                'first_name': 'College',
                'last_name': 'Administrator',
                'role': User.Role.ADMIN,
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('Admin@12345')
            admin_user.save()

        # 2. Departments
        cse, _ = Department.objects.get_or_create(
            department_code='CSE',
            defaults={'department_name': 'Computer Science and Engineering'},
        )
        ece, _ = Department.objects.get_or_create(
            department_code='ECE',
            defaults={'department_name': 'Electronics and Communication Engineering'},
        )
        mech, _ = Department.objects.get_or_create(
            department_code='MECH',
            defaults={'department_name': 'Mechanical Engineering'},
        )

        # 3. Academic Classes
        cse_2a, _ = AcademicClass.objects.get_or_create(
            department=cse, year_of_study=2, section='A', semester=3, academic_year=acad_year
        )
        ece_2a, _ = AcademicClass.objects.get_or_create(
            department=ece, year_of_study=2, section='A', semester=3, academic_year=acad_year
        )
        mech_2a, _ = AcademicClass.objects.get_or_create(
            department=mech, year_of_study=2, section='A', semester=3, academic_year=acad_year
        )

        # 4. Subjects with Configurable Assessment Patterns
        cs301, _ = Subject.objects.get_or_create(
            subject_code='CS301',
            defaults={
                'subject_name': 'Data Structures and Algorithms',
                'department': cse,
                'year_of_study': 2,
                'semester': 3,
                'maximum_internal_marks': Decimal('40.00'),
                'calculation_method': Subject.CalculationMethod.WEIGHTED_PERCENTAGE,
                'missing_mark_policy': Subject.MissingMarkPolicy.EXCLUDE_PENDING,
                'rounding_rule': Subject.RoundingRule.TWO_DECIMALS,
            },
        )
        cs302, _ = Subject.objects.get_or_create(
            subject_code='CS302',
            defaults={
                'subject_name': 'Database Management Systems',
                'department': cse,
                'year_of_study': 2,
                'semester': 3,
                'maximum_internal_marks': Decimal('40.00'),
                'calculation_method': Subject.CalculationMethod.WEIGHTED_PERCENTAGE,
                'missing_mark_policy': Subject.MissingMarkPolicy.EXCLUDE_PENDING,
                'rounding_rule': Subject.RoundingRule.TWO_DECIMALS,
            },
        )
        cs303, _ = Subject.objects.get_or_create(
            subject_code='CS303',
            defaults={
                'subject_name': 'Operating Systems Lab',
                'department': cse,
                'year_of_study': 2,
                'semester': 3,
                'maximum_internal_marks': Decimal('50.00'),
                'calculation_method': Subject.CalculationMethod.DIRECT_SUM,
                'missing_mark_policy': Subject.MissingMarkPolicy.EXCLUDE_PENDING,
                'rounding_rule': Subject.RoundingRule.NEAREST_INT,
            },
        )
        ec301, _ = Subject.objects.get_or_create(
            subject_code='EC301',
            defaults={
                'subject_name': 'Digital Signal Processing',
                'department': ece,
                'year_of_study': 2,
                'semester': 3,
                'maximum_internal_marks': Decimal('40.00'),
                'calculation_method': Subject.CalculationMethod.WEIGHTED_PERCENTAGE,
            },
        )
        me301, _ = Subject.objects.get_or_create(
            subject_code='ME301',
            defaults={
                'subject_name': 'Engineering Thermodynamics',
                'department': mech,
                'year_of_study': 2,
                'semester': 3,
                'maximum_internal_marks': Decimal('40.00'),
                'calculation_method': Subject.CalculationMethod.WEIGHTED_PERCENTAGE,
            },
        )

        # 5. Assessments (different patterns for different subjects!)
        cs301_specs = [
            ('Internal Test 1', Assessment.AssessmentType.INTERNAL_TEST, Decimal('50.00'), Decimal('30.00'), 1, Assessment.PublicationStatus.PUBLISHED),
            ('Internal Test 2', Assessment.AssessmentType.INTERNAL_TEST, Decimal('50.00'), Decimal('30.00'), 2, Assessment.PublicationStatus.PUBLISHED),
            ('Internal Test 3', Assessment.AssessmentType.INTERNAL_TEST, Decimal('50.00'), Decimal('20.00'), 3, Assessment.PublicationStatus.DRAFT),
            ('Assignment', Assessment.AssessmentType.ASSIGNMENT, Decimal('20.00'), Decimal('20.00'), 4, Assessment.PublicationStatus.PUBLISHED),
        ]
        cs301_assessments = {}
        for name, atype, max_m, wt, order, pub in cs301_specs:
            obj, _ = Assessment.objects.get_or_create(
                subject=cs301,
                assessment_name=name,
                defaults={
                    'assessment_type': atype,
                    'maximum_marks': max_m,
                    'weightage_percentage': wt,
                    'contributes_to_final': True,
                    'publication_status': pub,
                    'display_order': order,
                    'created_by': admin_user,
                },
            )
            cs301_assessments[name] = obj

        cs302_specs = [
            ('Internal Test 1', Assessment.AssessmentType.INTERNAL_TEST, Decimal('50.00'), Decimal('35.00'), 1, Assessment.PublicationStatus.PUBLISHED),
            ('Internal Test 2', Assessment.AssessmentType.INTERNAL_TEST, Decimal('50.00'), Decimal('35.00'), 2, Assessment.PublicationStatus.PUBLISHED),
            ('Assignment', Assessment.AssessmentType.ASSIGNMENT, Decimal('30.00'), Decimal('30.00'), 3, Assessment.PublicationStatus.PUBLISHED),
        ]
        cs302_assessments = {}
        for name, atype, max_m, wt, order, pub in cs302_specs:
            obj, _ = Assessment.objects.get_or_create(
                subject=cs302,
                assessment_name=name,
                defaults={
                    'assessment_type': atype,
                    'maximum_marks': max_m,
                    'weightage_percentage': wt,
                    'contributes_to_final': True,
                    'publication_status': pub,
                    'display_order': order,
                    'created_by': admin_user,
                },
            )
            cs302_assessments[name] = obj

        # Direct Sum Lab Assessments for CS303 (30 + 20 = 50)
        cs303_lab, _ = Assessment.objects.get_or_create(
            subject=cs303,
            assessment_name='Lab Record & Viva',
            defaults={
                'assessment_type': Assessment.AssessmentType.LAB,
                'maximum_marks': Decimal('30.00'),
                'weightage_percentage': Decimal('60.00'),
                'contributes_to_final': True,
                'publication_status': Assessment.PublicationStatus.PUBLISHED,
                'display_order': 1,
                'created_by': admin_user,
            },
        )
        cs303_exam, _ = Assessment.objects.get_or_create(
            subject=cs303,
            assessment_name='Model Practical',
            defaults={
                'assessment_type': Assessment.AssessmentType.LAB,
                'maximum_marks': Decimal('20.00'),
                'weightage_percentage': Decimal('40.00'),
                'contributes_to_final': True,
                'publication_status': Assessment.PublicationStatus.PUBLISHED,
                'display_order': 2,
                'created_by': admin_user,
            },
        )

        # 6. Staff Members (Dual role, Subject-Handler-only, ECE Class Incharge)
        def make_staff(username, email, staff_id, full_name, dept, designation, can_edit_pub=False):
            u, u_created = User.objects.get_or_create(
                username=username,
                defaults={'email': email, 'role': User.Role.STAFF},
            )
            if u_created:
                u.set_password('Staff@12345')
                u.save()
            sp, _ = StaffProfile.objects.get_or_create(
                user=u,
                defaults={
                    'staff_id': staff_id,
                    'full_name': full_name,
                    'department': dept,
                    'designation': designation,
                    'registered_email': email,
                    'can_edit_published_marks': can_edit_pub,
                },
            )
            return sp

        staff_ananya = make_staff(
            'staff_ananya', 'ananya.sharma@college.edu', 'STF101', 'Dr. Ananya Sharma', cse, 'Associate Professor', True
        )
        staff_vikram = make_staff(
            'staff_vikram', 'vikram.rao@college.edu', 'STF102', 'Prof. Vikram Rao', cse, 'Assistant Professor', False
        )
        staff_meera = make_staff(
            'staff_meera', 'meera.nair@college.edu', 'STF201', 'Prof. Meera Nair', ece, 'Assistant Professor', False
        )

        # Assignments
        ClassInchargeAssignment.objects.get_or_create(
            staff=staff_ananya,
            academic_class=cse_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )
        ClassInchargeAssignment.objects.get_or_create(
            staff=staff_meera,
            academic_class=ece_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )
        SubjectHandlerAssignment.objects.get_or_create(
            staff=staff_ananya,
            subject=cs301,
            academic_class=cse_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )
        SubjectHandlerAssignment.objects.get_or_create(
            staff=staff_vikram,
            subject=cs302,
            academic_class=cse_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )
        SubjectHandlerAssignment.objects.get_or_create(
            staff=staff_vikram,
            subject=cs303,
            academic_class=cse_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )
        SubjectHandlerAssignment.objects.get_or_create(
            staff=staff_meera,
            subject=ec301,
            academic_class=ece_2a,
            academic_year=acad_year,
            defaults={'assigned_by': admin_user, 'is_active': True},
        )

        # 7. Students
        def make_student(username, email, student_id, full_name, cls):
            u, u_created = User.objects.get_or_create(
                username=username,
                defaults={'email': email, 'role': User.Role.STUDENT},
            )
            if u_created:
                u.set_password('Student@12345')
                u.save()
            sp, _ = StudentProfile.objects.get_or_create(
                user=u,
                defaults={
                    'student_id': student_id,
                    'full_name': full_name,
                    'department': cls.department,
                    'academic_class': cls,
                    'year_of_study': cls.year_of_study,
                    'section': cls.section,
                    'semester': cls.semester,
                    'academic_year': cls.academic_year,
                    'registered_email': email,
                },
            )
            return sp

        cse_students = [
            make_student('student_aarav', 'aarav@college.edu', '24CSE001', 'Aarav Patel', cse_2a),
            make_student('student_diya', 'diya@college.edu', '24CSE002', 'Diya Menon', cse_2a),
            make_student('student_kabir', 'kabir@college.edu', '24CSE003', 'Kabir Verma', cse_2a),
            make_student('student_sana', 'sana@college.edu', '24CSE004', 'Sana Khan', cse_2a),
            make_student('student_rohan', 'rohan@college.edu', '24CSE005', 'Rohan Kulkarni', cse_2a),
        ]
        ece_students = [
            make_student('student_ishaan', 'ishaan@college.edu', '24ECE001', 'Ishaan Reddy', ece_2a),
            make_student('student_nisha', 'nisha@college.edu', '24ECE002', 'Nisha Iyer', ece_2a),
        ]
        mech_students = [
            make_student('student_arjun', 'arjun@college.edu', '24MECH001', 'Arjun Das', mech_2a),
        ]

        # Enrollments
        for st in cse_students:
            for subj in (cs301, cs302, cs303):
                StudentSubjectEnrollment.objects.get_or_create(
                    student=st, subject=subj, academic_class=cse_2a, academic_year=acad_year
                )
        for st in ece_students:
            StudentSubjectEnrollment.objects.get_or_create(
                student=st, subject=ec301, academic_class=ece_2a, academic_year=acad_year
            )
        for st in mech_students:
            StudentSubjectEnrollment.objects.get_or_create(
                student=st, subject=me301, academic_class=mech_2a, academic_year=acad_year
            )

        # 8. Seed Weekly Attendance Sessions (last 6 weekdays so charts look rich & realistic!)
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        # Pattern per student across 12 sessions:
        # Aarav: ~92% (Satisfactory), Diya: ~83% (Attention), Kabir: ~58% (Low!), Sana: 100%, Rohan: ~75%
        attendance_patterns = {
            '24CSE001': [True, True, True, True, True, False, True, True, True, True, True, True],
            '24CSE002': [True, True, False, True, True, True, True, False, True, True, True, True],
            '24CSE003': [True, False, False, True, False, True, False, True, False, True, True, True],
            '24CSE004': [True, True, True, True, True, True, True, True, True, True, True, True],
            '24CSE005': [True, True, True, False, True, True, False, True, True, False, True, True],
        }
        session_plan = [
            (0, cs301, 1, 'Arrays & Linked Lists', staff_ananya.user),
            (0, cs302, 2, 'ER Modeling Basics', staff_vikram.user),
            (1, cs301, 1, 'Stacks and Queues', staff_ananya.user),
            (1, cs303, 2, 'Linux Process Scheduling Lab', staff_vikram.user),
            (2, cs301, 1, 'Binary Trees Traversal', staff_ananya.user),
            (2, cs302, 2, 'Normalization 1NF-3NF', staff_vikram.user),
            (3, cs301, 1, 'AVL Trees Rotations', staff_ananya.user),
            (3, cs302, 2, 'SQL Joins & Subqueries', staff_vikram.user),
            (4, cs301, 1, 'Graph BFS & DFS', staff_ananya.user),
            (4, cs303, 2, 'IPC Shared Memory Lab', staff_vikram.user),
            (5, cs302, 1, 'Indexing & B+ Trees', staff_vikram.user),
            (5, cs301, 2, 'Shortest Path Algorithms', staff_ananya.user),
        ]
        for idx, (day_offset, subj, snum, topic, actor) in enumerate(session_plan):
            s_date = monday + timedelta(days=day_offset)
            session, _ = AttendanceSession.objects.get_or_create(
                subject=subj,
                academic_class=cse_2a,
                session_date=s_date,
                session_number=snum,
                defaults={'topic': topic, 'created_by': actor},
            )
            for st in cse_students:
                is_present = attendance_patterns[st.student_id][idx]
                AttendanceRecord.objects.get_or_create(
                    attendance_session=session,
                    student=st,
                    defaults={
                        'attendance_status': (
                            AttendanceRecord.Status.PRESENT if is_present else AttendanceRecord.Status.ABSENT
                        ),
                        'marked_by': actor,
                    },
                )

        # ECE attendance sample
        for day_offset in range(4):
            s_date = monday + timedelta(days=day_offset)
            session, _ = AttendanceSession.objects.get_or_create(
                subject=ec301,
                academic_class=ece_2a,
                session_date=s_date,
                session_number=1,
                defaults={'topic': f'DSP Lecture {day_offset + 1}', 'created_by': staff_meera.user},
            )
            for st in ece_students:
                status = (
                    AttendanceRecord.Status.ABSENT
                    if (st.student_id == '24ECE002' and day_offset == 2)
                    else AttendanceRecord.Status.PRESENT
                )
                AttendanceRecord.objects.get_or_create(
                    attendance_session=session,
                    student=st,
                    defaults={'attendance_status': status, 'marked_by': staff_meera.user},
                )

        # 9. Sample Internal Marks (Mix of Published + Draft to demonstrate visibility control!)
        cs301_sample_scores = {
            '24CSE001': {'Internal Test 1': Decimal('44.00'), 'Internal Test 2': Decimal('46.00'), 'Internal Test 3': Decimal('42.00'), 'Assignment': Decimal('19.00')},
            '24CSE002': {'Internal Test 1': Decimal('39.00'), 'Internal Test 2': Decimal('41.00'), 'Internal Test 3': Decimal('38.00'), 'Assignment': Decimal('18.00')},
            '24CSE003': {'Internal Test 1': Decimal('31.00'), 'Internal Test 2': Decimal('34.00'), 'Internal Test 3': Decimal('35.00'), 'Assignment': Decimal('15.00')},
            '24CSE004': {'Internal Test 1': Decimal('48.00'), 'Internal Test 2': Decimal('47.00'), 'Internal Test 3': Decimal('49.00'), 'Assignment': Decimal('20.00')},
            '24CSE005': {'Internal Test 1': Decimal('37.00'), 'Internal Test 2': Decimal('38.00'), 'Internal Test 3': Decimal('40.00'), 'Assignment': Decimal('17.00')},
        }
        for st in cse_students:
            for a_name, score in cs301_sample_scores[st.student_id].items():
                assess = cs301_assessments[a_name]
                mark, m_created = InternalMark.objects.get_or_create(
                    student=st,
                    assessment=assess,
                    defaults={
                        'subject': cs301,
                        'marks_obtained': score,
                        'entered_by': staff_ananya.user,
                        'publication_status': assess.publication_status,
                    },
                )
                if m_created:
                    MarkChangeHistory.objects.create(
                        internal_mark=mark,
                        previous_marks=None,
                        updated_marks=score,
                        changed_by=staff_ananya.user,
                        change_reason='Seeded initial assessment mark',
                    )

            # CS302 fully published marks
            for a_name, score in [
                ('Internal Test 1', Decimal('42.00')),
                ('Internal Test 2', Decimal('45.00')),
                ('Assignment', Decimal('27.00')),
            ]:
                assess = cs302_assessments[a_name]
                InternalMark.objects.get_or_create(
                    student=st,
                    assessment=assess,
                    defaults={
                        'subject': cs302,
                        'marks_obtained': score,
                        'entered_by': staff_vikram.user,
                        'publication_status': Assessment.PublicationStatus.PUBLISHED,
                    },
                )

            # CS303 Direct Sum Lab marks
            InternalMark.objects.get_or_create(
                student=st,
                assessment=cs303_lab,
                defaults={
                    'subject': cs303,
                    'marks_obtained': Decimal('26.00'),
                    'entered_by': staff_vikram.user,
                    'publication_status': Assessment.PublicationStatus.PUBLISHED,
                },
            )
            InternalMark.objects.get_or_create(
                student=st,
                assessment=cs303_exam,
                defaults={
                    'subject': cs303,
                    'marks_obtained': Decimal('18.00'),
                    'entered_by': staff_vikram.user,
                    'publication_status': Assessment.PublicationStatus.PUBLISHED,
                },
            )

        log_audit(
            admin_user,
            'SEED_SAMPLE_DATA',
            'System',
            '',
            'Seeded sample engineering college departments, classes, staff, students, attendance, and internal marks.',
        )

        self.stdout.write(self.style.SUCCESS('Sample college data seeded successfully!'))
        self.stdout.write('Demo Credentials:')
        self.stdout.write('  Admin   : admin / Admin@12345')
        self.stdout.write('  Staff   : staff_ananya (Class Incharge + Subject Handler) / Staff@12345')
        self.stdout.write('  Staff   : staff_vikram (Subject Handler only) / Staff@12345')
        self.stdout.write('  Student : student_aarav (Satisfactory) / Student@12345')
        self.stdout.write('  Student : student_kabir (Low Attendance Alert) / Student@12345')
