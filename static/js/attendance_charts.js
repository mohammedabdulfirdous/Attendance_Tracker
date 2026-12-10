/**
 * Chart.js visualisations using the gentle pastel colour palette.
 * Supports:
 * - Student weekly attendance bar/line toggle chart
 * - Overall attendance doughnut chart
 * - Admin department-wise students & attendance bar/line combo chart
 */
(function () {
    const COLORS = {
        primary: '#A8B8E8',
        primaryStrong: '#5B6FB5',
        secondary: '#C9D7F8',
        sage: '#B8DCC8',
        sageStrong: '#5FA682',
        warning: '#F6D49A',
        error: '#E9A5A5',
        errorStrong: '#D67C7C',
        text: '#333847',
        muted: '#747B8C',
        grid: '#ECEFF7',
    };

    let weeklyChartInstance = null;

    function buildWeeklyChart(canvas, weekly, chartType) {
        if (weeklyChartInstance) {
            weeklyChartInstance.destroy();
        }
        const ctx = canvas.getContext('2d');
        const isLine = chartType === 'line';

        weeklyChartInstance = new Chart(ctx, {
            type: isLine ? 'line' : 'bar',
            data: {
                labels: weekly.labels,
                datasets: [
                    {
                        label: 'Classes Attended',
                        data: weekly.attended,
                        backgroundColor: isLine ? 'rgba(184, 220, 200, 0.35)' : COLORS.sage,
                        borderColor: COLORS.sageStrong,
                        borderWidth: 2,
                        borderRadius: isLine ? 0 : 8,
                        tension: 0.32,
                        fill: isLine,
                    },
                    {
                        label: 'Classes Absent',
                        data: weekly.absent,
                        backgroundColor: isLine ? 'rgba(233, 165, 165, 0.25)' : COLORS.error,
                        borderColor: COLORS.errorStrong,
                        borderWidth: 2,
                        borderRadius: isLine ? 0 : 8,
                        tension: 0.32,
                        fill: isLine,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { color: COLORS.text, usePointStyle: true, padding: 16 },
                    },
                    tooltip: {
                        callbacks: {
                            afterBody: function (items) {
                                const idx = items[0].dataIndex;
                                const pct = weekly.percentages[idx];
                                const cond = weekly.conducted[idx];
                                return cond > 0 ? 'Daily Attendance: ' + pct + '%' : 'No classes conducted';
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { color: COLORS.muted },
                    },
                    y: {
                        beginAtZero: true,
                        ticks: { stepSize: 1, color: COLORS.muted },
                        grid: { color: COLORS.grid },
                        title: { display: true, text: 'Classes', color: COLORS.muted },
                    },
                },
            },
        });
    }

    function initStudentCharts() {
        const dataEl = document.getElementById('studentChartData');
        if (!dataEl || typeof Chart === 'undefined') return;

        let payload;
        try {
            payload = JSON.parse(dataEl.textContent);
        } catch (err) {
            return;
        }

        const weeklyCanvas = document.getElementById('weeklyAttendanceChart');
        if (weeklyCanvas && payload.weekly) {
            buildWeeklyChart(weeklyCanvas, payload.weekly, 'bar');

            document.querySelectorAll('[data-chart-type]').forEach(function (btn) {
                btn.addEventListener('click', function () {
                    document.querySelectorAll('[data-chart-type]').forEach(function (b) {
                        b.classList.remove('active');
                    });
                    btn.classList.add('active');
                    buildWeeklyChart(weeklyCanvas, payload.weekly, btn.getAttribute('data-chart-type'));
                });
            });
        }

        const doughnutCanvas = document.getElementById('overallAttendanceDoughnut');
        if (doughnutCanvas && payload.overall) {
            const attended = payload.overall.attended || 0;
            const absent = payload.overall.absent || 0;
            const hasData = attended + absent > 0;

            new Chart(doughnutCanvas.getContext('2d'), {
                type: 'doughnut',
                data: {
                    labels: hasData ? ['Present', 'Absent'] : ['No Classes Conducted'],
                    datasets: [
                        {
                            data: hasData ? [attended, absent] : [1],
                            backgroundColor: hasData ? [COLORS.sage, COLORS.error] : ['#E6EAF4'],
                            borderColor: '#FFFFFF',
                            borderWidth: 3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '72%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { color: COLORS.text, usePointStyle: true, padding: 14 },
                        },
                    },
                },
            });
        }
    }

    function initAdminCharts() {
        const dataEl = document.getElementById('adminChartData');
        if (!dataEl || typeof Chart === 'undefined') return;

        let data;
        try {
            data = JSON.parse(dataEl.textContent);
        } catch (err) {
            return;
        }

        const deptCanvas = document.getElementById('adminDepartmentChart');
        if (deptCanvas) {
            new Chart(deptCanvas.getContext('2d'), {
                type: 'bar',
                data: {
                    labels: data.dept_labels,
                    datasets: [
                        {
                            label: 'Students',
                            data: data.dept_students,
                            backgroundColor: COLORS.primary,
                            borderColor: COLORS.primaryStrong,
                            borderWidth: 1.5,
                            borderRadius: 8,
                            yAxisID: 'y',
                        },
                        {
                            label: 'Attendance %',
                            data: data.dept_attendance,
                            type: 'line',
                            borderColor: COLORS.sageStrong,
                            backgroundColor: COLORS.sage,
                            borderWidth: 2.5,
                            tension: 0.3,
                            pointRadius: 4,
                            yAxisID: 'y1',
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { color: COLORS.text, usePointStyle: true, padding: 16 },
                        },
                    },
                    scales: {
                        x: { grid: { display: false }, ticks: { color: COLORS.muted } },
                        y: {
                            beginAtZero: true,
                            position: 'left',
                            title: { display: true, text: 'Students', color: COLORS.muted },
                            grid: { color: COLORS.grid },
                        },
                        y1: {
                            beginAtZero: true,
                            max: 100,
                            position: 'right',
                            title: { display: true, text: 'Attendance %', color: COLORS.muted },
                            grid: { drawOnChartArea: false },
                        },
                    },
                },
            });
        }

        const overallCanvas = document.getElementById('adminOverallDoughnut');
        if (overallCanvas) {
            const p = data.overall_present || 0;
            const a = data.overall_absent || 0;
            const hasData = p + a > 0;

            new Chart(overallCanvas.getContext('2d'), {
                type: 'doughnut',
                data: {
                    labels: hasData ? ['Present', 'Absent'] : ['No Data'],
                    datasets: [
                        {
                            data: hasData ? [p, a] : [1],
                            backgroundColor: hasData ? [COLORS.primary, COLORS.error] : ['#E6EAF4'],
                            borderColor: '#FFFFFF',
                            borderWidth: 3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: '72%',
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: { color: COLORS.text, usePointStyle: true, padding: 14 },
                        },
                    },
                },
            });
        }
    }

    document.addEventListener('DOMContentLoaded', function () {
        initStudentCharts();
        initAdminCharts();
    });
})();
