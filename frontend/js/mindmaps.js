// mindmaps.js — Interactive Syllabus Mind Map Controller

let currentSubjectId = null;
let rawTreeData = null;
let collapsedNodeIds = new Set();

// Viewport Transform State
let scale = 1;
let translateX = 40;
let translateY = 200;
let isPanning = false;
let startX = 0;
let startY = 0;

document.addEventListener('DOMContentLoaded', async () => {
  if (!API.isAuthenticated()) {
    window.location.href = 'index.html';
    return;
  }

  setupPanZoom();
  await loadSubjects();
});

async function loadSubjects() {
  const select = document.getElementById('subjectSelect');
  const loader = document.getElementById('mindmapLoader');

  try {
    const res = await API.get('/api/subjects');
    const subjects = res.subjects || res.data || (Array.isArray(res) ? res : []);

    if (subjects.length === 0) {
      select.innerHTML = '<option value="">No subjects found</option>';
      loader.innerHTML = `
        <div style="font-size:2.5rem; margin-bottom:12px;">📚</div>
        <p style="font-weight:700; color:var(--text); margin-bottom:8px;">No Subjects Added Yet</p>
        <a href="subjects.html" class="btn btn-primary btn-sm">Add Subject</a>
      `;
      return;
    }

    select.innerHTML = '<option value="">-- Choose Subject --</option>' +
      subjects.map(s => `<option value="${s.id}">${s.name || s.subject_name}</option>`).join('');

    // If there is at least one subject, auto-select first
    if (subjects.length > 0) {
      select.value = subjects[0].id;
      handleSubjectChange();
    }
  } catch (err) {
    console.error('Error loading subjects:', err);
    loader.innerHTML = `<p style="color:var(--danger);">Error loading subjects: ${err.message}</p>`;
  }
}

async function handleSubjectChange() {
  const select = document.getElementById('subjectSelect');
  const subjectId = select.value;
  const loader = document.getElementById('mindmapLoader');

  if (!subjectId) {
    loader.style.display = 'flex';
    loader.innerHTML = '<p style="font-weight:700; color:var(--text);">Select a subject to render syllabus graph...</p>';
    clearGraph();
    return;
  }

  currentSubjectId = subjectId;
  collapsedNodeIds.clear();
  loader.style.display = 'flex';
  loader.innerHTML = `
    <i class="bi bi-diagram-3 spin" style="font-size:2.5rem; color:var(--primary); margin-bottom:12px;"></i>
    <span style="font-weight:700; color:var(--text);">Building visual graph hierarchy...</span>
  `;

  try {
    const res = await API.get(`/api/mindmaps/subject/${subjectId}`);
    rawTreeData = res.data || (res.nodes && res.nodes.length > 0 ? res.nodes[0] : null);

    if (!rawTreeData) {
      loader.innerHTML = `
        <div style="font-size:2.5rem; margin-bottom:12px;">🌱</div>
        <p style="font-weight:700; color:var(--text); margin-bottom:6px;">No Syllabus Hierarchy Found</p>
        <p style="color:var(--text-muted); font-size:0.85rem; max-width:320px; text-align:center;">Add modules and topics to this subject in the Syllabus tracker.</p>
      `;
      clearGraph();
      return;
    }

    loader.style.display = 'none';
    resetTransform();
    renderMindmap();
  } catch (err) {
    console.error('Error fetching mindmap:', err);
    loader.innerHTML = `<p style="color:var(--danger); font-weight:700;">Failed to load syllabus graph: ${err.message}</p>`;
    clearGraph();
  }
}

function clearGraph() {
  document.getElementById('linksGroup').innerHTML = '';
  document.getElementById('nodesGroup').innerHTML = '';
}

// Hierarchical Layout Calculation
function computeLayout(root) {
  const nodeWidth = 200;
  const nodeHeight = 44;
  const xSpacing = 260;
  const ySpacing = 64;

  let leafCounter = 0;

  function traverse(node, depth = 0) {
    node.depth = depth;
    node.width = nodeWidth;
    node.height = nodeHeight;
    node.x = depth * xSpacing + 40;

    const isCollapsed = collapsedNodeIds.has(node.id);
    const visibleChildren = (isCollapsed || !node.children) ? [] : node.children;

    if (visibleChildren.length === 0) {
      node.y = leafCounter * ySpacing + 40;
      leafCounter++;
    } else {
      visibleChildren.forEach(child => traverse(child, depth + 1));
      const firstChildY = visibleChildren[0].y;
      const lastChildY = visibleChildren[visibleChildren.length - 1].y;
      node.y = (firstChildY + lastChildY) / 2;
    }
  }

  leafCounter = 0;
  traverse(root, 0);
}

function renderMindmap() {
  if (!rawTreeData) return;

  computeLayout(rawTreeData);

  const linksGroup = document.getElementById('linksGroup');
  const nodesGroup = document.getElementById('nodesGroup');
  linksGroup.innerHTML = '';
  nodesGroup.innerHTML = '';

  const nodes = [];
  const links = [];

  function collect(node) {
    nodes.push(node);
    const isCollapsed = collapsedNodeIds.has(node.id);
    if (!isCollapsed && node.children && node.children.length > 0) {
      node.children.forEach(child => {
        links.push({ source: node, target: child });
        collect(child);
      });
    }
  }

  collect(rawTreeData);

  // Render Links (Cubic Bezier curve with animated stroke draw)
  links.forEach(l => {
    const sx = l.source.x + l.source.width;
    const sy = l.source.y + l.source.height / 2;
    const tx = l.target.x;
    const ty = l.target.y + l.target.height / 2;
    const cx = (sx + tx) / 2;

    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', `M ${sx} ${sy} C ${cx} ${sy}, ${cx} ${ty}, ${tx} ${ty}`);
    path.setAttribute('class', 'link-path link-animated');
    path.setAttribute('data-source', l.source.id);
    path.setAttribute('data-target', l.target.id);
    path.style.setProperty('--depth', l.source.depth || 0);
    linksGroup.appendChild(path);
    try {
      const len = path.getTotalLength();
      path.style.strokeDasharray = `${len}`;
      path.style.strokeDashoffset = `${len}`;
    } catch {}
  });

  // Render Nodes
  nodes.forEach(n => {
    const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    g.setAttribute('transform', `translate(${n.x}, ${n.y})`);
    g.setAttribute('class', 'mindmap-node');
    g.style.setProperty('--depth', n.depth || 0);
    g.style.cursor = 'pointer';

    // Color based on type — Blue + Black Dark Theme
    let fill = '#111827';
    let stroke = '#3B82F6';
    let textColor = '#F8FAFC';
    if (n.type === 'subject' || n.type === 'root') {
      fill = '#2563EB';
      stroke = '#60A5FA';
      textColor = '#FFFFFF';
    } else if (n.type === 'module' || n.type === 'unit') {
      fill = '#0B1120';
      stroke = '#3B82F6';
      textColor = '#60A5FA';
    } else {
      fill = '#111827';
      stroke = '#1E293B';
      textColor = '#F8FAFC';
    }

    const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    rect.setAttribute('width', n.width);
    rect.setAttribute('height', n.height);
    rect.setAttribute('fill', fill);
    rect.setAttribute('stroke', stroke);
    rect.setAttribute('class', 'node-rect');
    g.appendChild(rect);

    // Node Text
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    text.setAttribute('x', 14);
    text.setAttribute('y', n.height / 2 + 5);
    text.setAttribute('class', 'node-text');
    text.setAttribute('fill', textColor);
    text.setAttribute('font-size', n.type === 'subject' ? '13' : '12');

    // Truncate text if too long
    const title = n.name || 'Untitled';
    const maxChars = 22;
    const truncated = title.length > maxChars ? title.slice(0, maxChars) + '...' : title;
    text.textContent = (n.children && n.children.length > 0 ? (collapsedNodeIds.has(n.id) ? '▶ ' : '▼ ') : '• ') + truncated;
    g.appendChild(text);

    // Title tooltip
    const titleEl = document.createElementNS('http://www.w3.org/2000/svg', 'title');
    titleEl.textContent = title;
    g.appendChild(titleEl);

    // Click handler to toggle collapse
    g.addEventListener('click', (e) => {
      e.stopPropagation();
      if (n.children && n.children.length > 0) {
        if (collapsedNodeIds.has(n.id)) {
          collapsedNodeIds.delete(n.id);
        } else {
          collapsedNodeIds.add(n.id);
        }
        renderMindmap();
      }
    });

    // Hover path energy flow highlight
    g.addEventListener('mouseenter', () => {
      linksGroup.querySelectorAll('.link-path').forEach((p) => {
        const src = p.getAttribute('data-source');
        const tgt = p.getAttribute('data-target');
        if (src === String(n.id) || tgt === String(n.id)) {
          p.classList.add('link-flow');
        }
      });
    });
    g.addEventListener('mouseleave', () => {
      linksGroup.querySelectorAll('.link-path.link-flow').forEach((p) => {
        p.classList.remove('link-flow');
      });
    });

    nodesGroup.appendChild(g);
  });
}

// Pan & Zoom Controls
function setupPanZoom() {
  const svg = document.getElementById('mindmapSvg');

  svg.addEventListener('mousedown', (e) => {
    if (e.target.closest('g.node-rect') || e.target.closest('.floating-toolbar')) return;
    isPanning = true;
    startX = e.clientX - translateX;
    startY = e.clientY - translateY;
  });

  window.addEventListener('mousemove', (e) => {
    if (!isPanning) return;
    translateX = e.clientX - startX;
    translateY = e.clientY - startY;
    applyTransform();
  });

  window.addEventListener('mouseup', () => {
    isPanning = false;
  });

  svg.addEventListener('wheel', (e) => {
    e.preventDefault();
    const zoomFactor = 1.1;
    if (e.deltaY < 0) {
      scale = Math.min(2.5, scale * zoomFactor);
    } else {
      scale = Math.max(0.4, scale / zoomFactor);
    }
    applyTransform();
  }, { passive: false });
}

function applyTransform(smooth = false) {
  const group = document.getElementById('viewportGroup');
  if (!group) return;
  if (smooth) {
    group.classList.add('smooth-pan');
    clearTimeout(group._smoothTimer);
    group._smoothTimer = setTimeout(() => group.classList.remove('smooth-pan'), 360);
  } else {
    group.classList.remove('smooth-pan');
  }
  group.setAttribute('transform', `translate(${translateX}, ${translateY}) scale(${scale})`);
}

function zoomIn() {
  scale = Math.min(2.5, scale * 1.2);
  applyTransform(true);
}

function zoomOut() {
  scale = Math.max(0.4, scale / 1.2);
  applyTransform(true);
}

function resetTransform() {
  scale = 1;
  translateX = 40;
  translateY = 180;
  applyTransform(true);
}

function exportSvg() {
  const svg = document.getElementById('mindmapSvg');
  const serializer = new XMLSerializer();
  const source = serializer.serializeToString(svg);
  const blob = new Blob([source], { type: 'image/svg+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `mindmap-${currentSubjectId || 'syllabus'}.svg`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
