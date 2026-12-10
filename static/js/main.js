/**
 * Main interactive helpers for Attendance Tracker & Internal Marks System:
 * - Mobile sidebar drawer toggle
 * - Show/Hide password toggle
 * - Attendance bulk mark-all controls & live summary counter
 * - Client-side marks range validation & destructive action confirmations
 */
document.addEventListener('DOMContentLoaded', function () {
    // 1. Mobile sidebar toggle
    const menuToggle = document.getElementById('menuToggleBtn');
    const sidebar = document.getElementById('appSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (backdrop) backdrop.classList.remove('open');
    }

    if (menuToggle && sidebar) {
        menuToggle.addEventListener('click', function () {
            sidebar.classList.toggle('open');
            if (backdrop) backdrop.classList.toggle('open');
        });
    }
    if (backdrop) {
        backdrop.addEventListener('click', closeSidebar);
    }

    // 2. Show/Hide password toggle
    document.querySelectorAll('[data-toggle-password]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const targetId = btn.getAttribute('data-toggle-password');
            const input = document.getElementById(targetId);
            if (!input) return;
            if (input.type === 'password') {
                input.type = 'text';
                btn.textContent = 'Hide';
                btn.setAttribute('aria-label', 'Hide password');
            } else {
                input.type = 'password';
                btn.textContent = 'Show';
                btn.setAttribute('aria-label', 'Show password');
            }
        });
    });

    // 3. Dismissible flash alerts
    document.querySelectorAll('.alert-close').forEach(function (btn) {
        btn.addEventListener('click', function () {
            const alertEl = btn.closest('.alert');
            if (alertEl) alertEl.remove();
        });
    });

    // 4. Confirm before destructive actions
    document.querySelectorAll('[data-confirm]').forEach(function (el) {
        el.addEventListener('click', function (e) {
            const msg = el.getAttribute('data-confirm') || 'Are you sure you want to proceed?';
            if (!window.confirm(msg)) {
                e.preventDefault();
            }
        });
    });

    // 5. Attendance bulk Present / Absent toggles & live counter
    const markAllPresentBtn = document.getElementById('markAllPresentBtn');
    const markAllAbsentBtn = document.getElementById('markAllAbsentBtn');

    function updateAttendanceCounters() {
        const presentEl = document.getElementById('livePresentCount');
        const absentEl = document.getElementById('liveAbsentCount');
        if (!presentEl || !absentEl) return;
        const presentCount = document.querySelectorAll('input.att-radio[value="PRESENT"]:checked').length;
        const absentCount = document.querySelectorAll('input.att-radio[value="ABSENT"]:checked').length;
        presentEl.textContent = presentCount;
        absentEl.textContent = absentCount;
    }

    if (markAllPresentBtn) {
        markAllPresentBtn.addEventListener('click', function () {
            document.querySelectorAll('input.att-radio[value="PRESENT"]').forEach(function (r) {
                r.checked = true;
            });
            updateAttendanceCounters();
        });
    }
    if (markAllAbsentBtn) {
        markAllAbsentBtn.addEventListener('click', function () {
            document.querySelectorAll('input.att-radio[value="ABSENT"]').forEach(function (r) {
                r.checked = true;
            });
            updateAttendanceCounters();
        });
    }
    document.querySelectorAll('input.att-radio').forEach(function (r) {
        r.addEventListener('change', updateAttendanceCounters);
    });
    updateAttendanceCounters();

    // 6. Client-side numeric & max-marks guard on marks entry inputs
    document.querySelectorAll('.marks-input').forEach(function (input) {
        input.addEventListener('input', function () {
            const maxVal = parseFloat(input.getAttribute('max'));
            const val = parseFloat(input.value);
            if (input.value !== '' && (isNaN(val) || val < 0 || (!isNaN(maxVal) && val > maxVal))) {
                input.style.borderColor = '#D97E7E';
                input.style.backgroundColor = '#FCEAEA';
            } else {
                input.style.borderColor = '';
                input.style.backgroundColor = '';
            }
        });
    });

    // 7. Role selector redirect on login page if user switches portal dropdown
    const roleSelect = document.getElementById('id_role');
    if (roleSelect && roleSelect.getAttribute('data-sync-url') === 'true') {
        roleSelect.addEventListener('change', function () {
            const slugMap = { STUDENT: 'student', STAFF: 'staff', ADMIN: 'admin' };
            const slug = slugMap[roleSelect.value];
            if (slug) {
                window.location.href = '/login/' + slug + '/';
            }
        });
    }
});
