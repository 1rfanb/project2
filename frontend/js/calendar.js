// calendar.js — Academic Calendar & Schedule Controller

let currentDate = new Date();
let viewYear = currentDate.getFullYear();
let viewMonth = currentDate.getMonth(); // 0-indexed
let monthEvents = [];
let userSubjects = [];

document.addEventListener('DOMContentLoaded', async () => {
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  await loadSubjects();
  await loadMonthEvents();
});

async function loadSubjects() {
  try {
    const res = await API.get('/api/subjects');
    userSubjects = res.subjects || res.data || (Array.isArray(res) ? res : []);
    const select = document.getElementById('eventSubject');
    if (select) {
      select.innerHTML = '<option value="">None</option>' +
        userSubjects.map(s => `<option value="${s.id}">${s.name || s.subject_name}</option>`).join('');
    }
  } catch (err) {
    console.error('Error loading subjects:', err);
  }
}

async function loadMonthEvents() {
  updateMonthHeader();

  // Calculate start and end date for calendar range
  const firstDayOfMonth = new Date(viewYear, viewMonth, 1);
  const lastDayOfMonth = new Date(viewYear, viewMonth + 1, 0);

  // Extend to cover surrounding visible days
  const startDateStr = new Date(viewYear, viewMonth, 1 - firstDayOfMonth.getDay()).toISOString().split('T')[0];
  const endDateStr = new Date(viewYear, viewMonth + 1, 7 - lastDayOfMonth.getDay()).toISOString().split('T')[0];

  try {
    const userId = API.getCurrentUser()?.id;
    if (!userId) throw new Error('Missing user session');
    const res = await API.get(`/api/calendar/events/${userId}?start=${startDateStr}&end=${endDateStr}`);
    monthEvents = res.events || [];
  } catch (err) {
    console.error('Failed to load events:', err);
    monthEvents = [];
  }

  renderCalendarGrid();
}

function updateMonthHeader() {
  const monthNames = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
  ];
  document.getElementById('currentMonthYearText').textContent = `${monthNames[viewMonth]} ${viewYear}`;
}

function renderCalendarGrid() {
  const grid = document.getElementById('calendarGrid');
  // Preserve the 7 headers
  const headers = Array.from(grid.querySelectorAll('.calendar-day-header'));
  grid.innerHTML = '';
  headers.forEach(h => grid.appendChild(h));

  const firstDayOfMonth = new Date(viewYear, viewMonth, 1);
  const startDayIndex = firstDayOfMonth.getDay(); // 0 = Sun
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate();
  const prevMonthDays = new Date(viewYear, viewMonth, 0).getDate();

  const today = new Date();
  const isCurrentMonthView = today.getFullYear() === viewYear && today.getMonth() === viewMonth;

  // Days from previous month
  for (let i = startDayIndex - 1; i >= 0; i--) {
    const dayNum = prevMonthDays - i;
    const prevDate = new Date(viewYear, viewMonth - 1, dayNum);
    grid.appendChild(createDayCell(dayNum, prevDate, true));
  }

  // Days in current month
  for (let d = 1; d <= daysInMonth; d++) {
    const cellDate = new Date(viewYear, viewMonth, d);
    const isToday = isCurrentMonthView && today.getDate() === d;
    grid.appendChild(createDayCell(d, cellDate, false, isToday));
  }

  // Trailing days from next month to complete row of 7
  const totalRendered = startDayIndex + daysInMonth;
  const remaining = (7 - (totalRendered % 7)) % 7;
  for (let n = 1; n <= remaining; n++) {
    const nextDate = new Date(viewYear, viewMonth + 1, n);
    grid.appendChild(createDayCell(n, nextDate, true));
  }
}

function createDayCell(dayNum, dateObj, isOtherMonth, isToday = false) {
  const cell = document.createElement('div');
  cell.className = `calendar-cell ${isOtherMonth ? 'other-month' : ''} ${isToday ? 'today' : ''}`;

  const dateStr = formatDateYMD(dateObj);

  // Day number header
  const numSpan = document.createElement('div');
  numSpan.className = 'day-num';
  numSpan.textContent = dayNum;
  cell.appendChild(numSpan);

  // Filter events matching this date
  const dayEvents = monthEvents.filter(e => {
    if (!e.start_time) return false;
    const evDate = e.start_time.split('T')[0].split(' ')[0];
    return evDate === dateStr;
  });

  dayEvents.forEach(ev => {
    const chip = document.createElement('div');
    const evType = ev.category || ev.event_type || 'study_session';
    const typeClass = `event-${evType}`;
    chip.className = `event-chip ${typeClass}`;
    chip.title = `${ev.title} (${evType})`;
    chip.textContent = ev.title;
    chip.addEventListener('click', (e) => {
      e.stopPropagation();
      openEventModal(ev);
    });
    cell.appendChild(chip);
  });

  // Clicking empty area on cell opens modal for that date
  cell.addEventListener('click', () => {
    openEventModal(null, dateStr);
  });

  return cell;
}

function formatDateYMD(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

// Navigation
function prevMonth() {
  viewMonth--;
  if (viewMonth < 0) {
    viewMonth = 11;
    viewYear--;
  }
  loadMonthEvents();
}

function nextMonth() {
  viewMonth++;
  if (viewMonth > 11) {
    viewMonth = 0;
    viewYear++;
  }
  loadMonthEvents();
}

function goToToday() {
  const now = new Date();
  viewYear = now.getFullYear();
  viewMonth = now.getMonth();
  loadMonthEvents();
}

// Modal management
function openEventModal(event = null, presetDateStr = null) {
  const modal = document.getElementById('eventModal');
  const titleEl = document.getElementById('modalTitle');
  const deleteBtn = document.getElementById('deleteEventBtn');

  if (event) {
    titleEl.textContent = 'Edit Academic Event';
    document.getElementById('eventId').value = event.id;
    document.getElementById('eventTitle').value = event.title;
    document.getElementById('eventType').value = event.category || event.event_type || 'exam';
    document.getElementById('eventSubject').value = event.subject_id || '';
    document.getElementById('eventDesc').value = event.description || '';
    
    // Format start and end time for datetime-local
    if (event.start_time) {
      document.getElementById('eventStart').value = event.start_time.replace(' ', 'T').slice(0, 16);
    }
    if (event.end_time) {
      document.getElementById('eventEnd').value = event.end_time.replace(' ', 'T').slice(0, 16);
    } else {
      document.getElementById('eventEnd').value = '';
    }
    deleteBtn.style.display = 'block';
  } else {
    titleEl.textContent = 'Add Academic Event';
    document.getElementById('eventId').value = '';
    document.getElementById('eventTitle').value = '';
    document.getElementById('eventType').value = 'exam';
    document.getElementById('eventSubject').value = '';
    document.getElementById('eventDesc').value = '';
    
    const defaultDate = presetDateStr || formatDateYMD(new Date());
    document.getElementById('eventStart').value = `${defaultDate}T09:00`;
    document.getElementById('eventEnd').value = `${defaultDate}T10:30`;
    deleteBtn.style.display = 'none';
  }

  modal.style.display = 'flex';
}

function closeEventModal() {
  document.getElementById('eventModal').style.display = 'none';
}

async function handleSaveEvent(e) {
  e.preventDefault();
  const id = document.getElementById('eventId').value;
  const title = document.getElementById('eventTitle').value.trim();
  const event_type = document.getElementById('eventType').value;
  const subject_id = document.getElementById('eventSubject').value ? parseInt(document.getElementById('eventSubject').value, 10) : null;
  const description = document.getElementById('eventDesc').value.trim();
  const start_time = document.getElementById('eventStart').value;
  const end_time = document.getElementById('eventEnd').value || null;

  if (!title || !start_time) {
    alert('Title and start time are required.');
    return;
  }

  const payload = {
    title,
    category: event_type,
    event_type,
    subject_id,
    description,
    start_time,
    end_time,
    all_day: false,
    reminder_minutes: 60
  };

  try {
    if (id) {
      await API.put(`/api/calendar/events/${id}`, payload);
    } else {
      await API.post('/api/calendar/events', payload);
    }
    closeEventModal();
    await loadMonthEvents();
  } catch (err) {
    alert('Failed to save event: ' + err.message);
  }
}

async function handleDeleteEvent() {
  const id = document.getElementById('eventId').value;
  if (!id) return;
  if (!confirm('Are you sure you want to delete this event?')) return;

  try {
    await API.delete(`/api/calendar/events/${id}`);
    closeEventModal();
    await loadMonthEvents();
  } catch (err) {
    alert('Failed to delete event: ' + err.message);
  }
}

async function exportIcsFile() {
  try {
    const token = API.getToken();
    const userId = API.getCurrentUser()?.id;
    if (!userId) throw new Error('Missing user session');
    const response = await fetch(`/api/calendar/export/${userId}.ics`, {
      headers: {
        'Authorization': `Bearer ${token}`
      }
    });

    if (!response.ok) {
      throw new Error(`Export failed (${response.status})`);
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `academic-calendar-${formatDateYMD(new Date())}.ics`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  } catch (err) {
    alert('Failed to export .ics file: ' + err.message);
  }
}
