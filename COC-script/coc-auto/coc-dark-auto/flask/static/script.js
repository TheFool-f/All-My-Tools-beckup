// ==================== 配置 ====================
const API_URL = '/load_data';

// ==================== DOM 元素 ====================
const fixedCardsContainer = document.getElementById('fixedCards');
const dynamicTestsContainer = document.getElementById('dynamicTests');
const builderCountBadge = document.getElementById('builder-count');
const homeCountBadge = document.getElementById('home-count');
const testCountBadge = document.getElementById('test-count');
const messageDiv = document.getElementById('message');

// 弹窗 DOM
const modalOverlay = document.getElementById('modalOverlay');
const modalTitle   = document.getElementById('modalTitle');
const modalClose   = document.getElementById('modalClose');
const modalCancel  = document.getElementById('modalCancel');
const modalConfirm = document.getElementById('modalConfirm');
const bubbleList   = document.getElementById('bubbleList');

// ==================== 全局状态 ====================
// currentEditType: "builder" | "home" | "test"
let currentEditType = null;
// 仅 test 时使用，记录 test 的 key（如 "test1"）
let currentTestName = null;
// 弹窗内的气泡数据（统一用对象）：
//   builder / home: { x, y }
//   test:           { description, rgb, x, y }
let currentPositions = [];
// 拖拽索引
let dragIndex = null;

// ==================== 辅助函数 ====================
function showMessage(text, type = 'error') {
    messageDiv.textContent = text;
    messageDiv.className = `message ${type}`;
}

function clearMessage() {
    messageDiv.textContent = '';
    messageDiv.className = 'message';
}

function rgbToStyle(rgbArray) {
    if (!Array.isArray(rgbArray) || rgbArray.length < 3) return '#cccccc';
    return `rgb(${rgbArray[0]}, ${rgbArray[1]}, ${rgbArray[2]})`;
}

// ====================================================================
// 渲染固定卡片 (builder / home)
// ====================================================================
function renderFixedCards(builderPos = [], homePos = []) {
    fixedCardsContainer.innerHTML = '';

    builderCountBadge.textContent = `${builderPos.length} 个坐标`;
    homeCountBadge.textContent = `${homePos.length} 个坐标`;

    // ---------- builder 卡片 ----------
    const builderCard = document.createElement('div');
    builderCard.className = 'fixed-card';
    builderCard.innerHTML = `
        <h3><i>🏗️</i> builder_troop_card_pos</h3>
        <div class="pos-list" id="builderPosList"></div>
    `;
    const builderList = builderCard.querySelector('#builderPosList');

    if (builderPos.length === 0) {
        builderList.innerHTML = '<div class="empty-hint">暂无坐标数据</div>';
    } else {
        builderPos.forEach((coord) => {
            const x = coord[0] ?? '?';
            const y = coord[1] ?? '?';
            const item = document.createElement('div');
            item.className = 'pos-item';
            item.textContent = `[${x}, ${y}]`;
            builderList.appendChild(item);
        });
    }

    // ---------- home 卡片 ----------
    const homeCard = document.createElement('div');
    homeCard.className = 'fixed-card';
    homeCard.innerHTML = `
        <h3><i>🏠</i> home_troop_card_pos</h3>
        <div class="pos-list" id="homePosList"></div>
    `;
    const homeList = homeCard.querySelector('#homePosList');

    if (homePos.length === 0) {
        homeList.innerHTML = '<div class="empty-hint">暂无坐标数据</div>';
    } else {
        homePos.forEach((coord) => {
            const x = coord[0] ?? '?';
            const y = coord[1] ?? '?';
            const item = document.createElement('div');
            item.className = 'pos-item';
            item.textContent = `[${x}, ${y}]`;
            homeList.appendChild(item);
        });
    }

    // ---------- 整卡点击 → 打开弹窗 ----------
    builderCard.addEventListener('click', () => {
        const positions = builderPos.map(p => ({ x: p[0], y: p[1] }));
        openEditModal('builder', positions);
    });
    homeCard.addEventListener('click', () => {
        const positions = homePos.map(p => ({ x: p[0], y: p[1] }));
        openEditModal('home', positions);
    });

    fixedCardsContainer.appendChild(builderCard);
    fixedCardsContainer.appendChild(homeCard);
}

// ====================================================================
// 渲染动态测试项 (test1, test2, ...)
// ====================================================================
function renderDynamicTests(data) {
    dynamicTestsContainer.innerHTML = '';

    const testKeys = Object.keys(data).filter(key => {
        if (!key.startsWith('test')) return false;
        const val = data[key];
        return val && typeof val === 'object' && Array.isArray(val.position);
    });

    testCountBadge.textContent = `${testKeys.length} 个测试项`;

    if (testKeys.length === 0) {
        dynamicTestsContainer.innerHTML = '<div class="empty-hint" style="grid-column:1/-1;">暂无动态测试项</div>';
        return;
    }

    testKeys.forEach(testKey => {
        const testItem = data[testKey];
        const positionArray = testItem.position || [];

        const card = document.createElement('div');
        card.className = 'test-card';

        // 卡片头部
        const header = document.createElement('div');
        header.className = 'test-card-header';
        header.innerHTML = `🔬 ${testKey} <span>${positionArray.length} 个位置</span>`;
        card.appendChild(header);

        // 卡片主体
        const body = document.createElement('div');
        body.className = 'test-card-body';

        if (positionArray.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'empty-hint';
            empty.textContent = '无位置数据';
            body.appendChild(empty);
        } else {
            positionArray.forEach(pos => {
                const desc = pos.description || '未知';
                const rgb = pos.rgb || [200, 200, 200];
                const x = pos.x ?? '?';
                const y = pos.y ?? '?';

                const itemDiv = document.createElement('div');
                itemDiv.className = 'position-item';

                const colorDot = document.createElement('div');
                colorDot.className = 'color-dot';
                colorDot.style.backgroundColor = rgbToStyle(rgb);
                colorDot.title = `rgb(${rgb.join(', ')})`;

                const descSpan = document.createElement('span');
                descSpan.className = 'pos-desc';
                descSpan.textContent = desc;

                const coordSpan = document.createElement('span');
                coordSpan.className = 'pos-coord';
                coordSpan.textContent = `(${x}, ${y})`;

                itemDiv.appendChild(colorDot);
                itemDiv.appendChild(descSpan);
                itemDiv.appendChild(coordSpan);
                body.appendChild(itemDiv);
            });
        }

        card.appendChild(body);

        // ---------- 整卡点击 → 打开弹窗 ----------
        card.addEventListener('click', () => {
            const positions = positionArray.map(pos => ({
                description: pos.description || '',
                rgb: pos.rgb || [200, 200, 200],
                x: pos.x ?? 0,
                y: pos.y ?? 0
            }));
            openEditModal('test', positions, testKey);
        });

        dynamicTestsContainer.appendChild(card);
    });
}

// ====================================================================
// 主加载函数
// ====================================================================
async function loadData() {
    clearMessage();
    showMessage('⏳ 正在加载数据...', 'info');

    try {
        const response = await fetch(API_URL, {
            method: 'GET',
            headers: { 'Accept': 'application/json' }
        });

        if (!response.ok) {
            throw new Error(`HTTP 错误 ${response.status} - ${response.statusText}`);
        }

        const data = await response.json();
        console.log('📥 收到的数据:', data);

        const builderPos = Array.isArray(data.builder_troop_card_pos) ? data.builder_troop_card_pos : [];
        const homePos    = Array.isArray(data.home_troop_card_pos)    ? data.home_troop_card_pos    : [];

        renderFixedCards(builderPos, homePos);
        renderDynamicTests(data);

        clearMessage();
    } catch (error) {
        console.error('❌ 加载数据失败:', error);
        showMessage(`加载失败: ${error.message}。请确认 Flask 服务器已启动并允许跨域 (CORS)`, 'error');

        fixedCardsContainer.innerHTML = '<div class="empty-hint">无法获取数据，请检查服务器连接</div>';
        dynamicTestsContainer.innerHTML = '<div class="empty-hint" style="grid-column:1/-1;">无法获取数据</div>';
        builderCountBadge.textContent = '0 个坐标';
        homeCountBadge.textContent = '0 个坐标';
        testCountBadge.textContent = '0 个测试项';
    }
}

// ====================================================================
// 编辑弹窗逻辑
// ====================================================================
function openEditModal(type, positions, testName = null) {
    currentEditType = type;
    currentTestName = testName;
    currentPositions = JSON.parse(JSON.stringify(positions));  // 深拷贝

    if (type === 'builder') {
        modalTitle.textContent = '编辑 builder_troop_card_pos';
    } else if (type === 'home') {
        modalTitle.textContent = '编辑 home_troop_card_pos';
    } else {
        modalTitle.textContent = `编辑 ${testName}`;
    }

    renderBubbles();
    modalOverlay.style.display = 'flex';
}

function closeEditModal() {
    modalOverlay.style.display = 'none';
    currentEditType = null;
    currentTestName = null;
    currentPositions = [];
    dragIndex = null;
}

// ====================================================================
// 渲染气泡列表
// ====================================================================
function renderBubbles() {
    bubbleList.innerHTML = '';

    currentPositions.forEach((pos, index) => {
        const bubble = document.createElement('div');
        bubble.className = 'bubble';
        bubble.draggable = true;
        bubble.dataset.index = index;

        // ---------- 气泡内容 ----------
        if (currentEditType === 'test') {
            const dot = document.createElement('span');
            dot.className = 'bubble-dot';
            dot.style.backgroundColor = rgbToStyle(pos.rgb || [200, 200, 200]);
            dot.title = `rgb(${(pos.rgb || []).join(', ')})`;
            bubble.appendChild(dot);

            const nameSpan = document.createElement('span');
            nameSpan.className = 'bubble-name';
            nameSpan.textContent = pos.description || '未命名';
            nameSpan.title = pos.description || '';
            bubble.appendChild(nameSpan);

            const coordSpan = document.createElement('span');
            coordSpan.className = 'bubble-coord';
            coordSpan.textContent = `(${pos.x}, ${pos.y})`;
            bubble.appendChild(coordSpan);
        } else {
            bubble.textContent = `[${pos.x}, ${pos.y}]`;
        }

        // ---------- 删除按钮 ----------
        const del = document.createElement('span');
        del.className = 'bubble-delete';
        del.textContent = '✕';
        del.title = '删除';
        del.addEventListener('click', (e) => {
            e.stopPropagation();
            currentPositions.splice(index, 1);
            renderBubbles();
        });
        bubble.appendChild(del);

        // ---------- 拖拽排序 ----------
        bubble.addEventListener('dragstart', handleDragStart);
        bubble.addEventListener('dragover',  handleDragOver);
        bubble.addEventListener('dragleave', handleDragLeave);
        bubble.addEventListener('drop',      handleDrop);
        bubble.addEventListener('dragend',   handleDragEnd);

        bubbleList.appendChild(bubble);
    });

    // ---------- 末尾 ＋ 气泡 ----------
    const addBubble = document.createElement('div');
    addBubble.className = 'bubble bubble-add';
    addBubble.textContent = '＋';
    addBubble.title = '添加新坐标';
    addBubble.addEventListener('click', handleAddPosition);
    bubbleList.appendChild(addBubble);
}

// ====================================================================
// 拖拽排序
// ====================================================================
function handleDragStart(e) {
    dragIndex = Number(this.dataset.index);
    this.classList.add('dragging');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', String(dragIndex));
}

function handleDragOver(e) {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    this.classList.add('drag-over');
}

function handleDragLeave() {
    this.classList.remove('drag-over');
}

function handleDrop(e) {
    e.preventDefault();
    this.classList.remove('drag-over');
    const targetIndex = Number(this.dataset.index);
    if (dragIndex === null || dragIndex === targetIndex) return;

    const [moved] = currentPositions.splice(dragIndex, 1);
    currentPositions.splice(targetIndex, 0, moved);
    renderBubbles();
}

function handleDragEnd() {
    this.classList.remove('dragging');
    document.querySelectorAll('.bubble.drag-over')
        .forEach(b => b.classList.remove('drag-over'));
    dragIndex = null;
}

// ====================================================================
// 添加新坐标
// ====================================================================
async function handleAddPosition() {
    const btn = bubbleList.querySelector('.bubble-add');
    if (!btn || btn.classList.contains('loading')) return;

    // ★ test 卡片：先让用户输入 description
    let description = '';
    if (currentEditType === 'test') {
        description = prompt('请输入这个坐标的名字 (description):', '');
        if (description === null) return;
        description = description.trim();
        if (!description) {
            alert('名字不能为空');
            return;
        }
    }

    btn.classList.add('loading');
    btn.textContent = '…';

    try {
        const res = await fetch('/get_position');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const pos = await res.json();   // 期望 [x, y, [r,g,b]]

        if (!Array.isArray(pos) || pos.length < 3) {
            throw new Error('返回格式不正确，期望 [x, y, [r,g,b]]');
        }
        const [x, y, rgb] = pos;

        if (currentEditType === 'test') {
            currentPositions.push({
                description: description,
                rgb: rgb,
                x: x,
                y: y
            });
        } else {
            currentPositions.push({ x: x, y: y });
        }

        renderBubbles();
    } catch (err) {
        console.error('获取坐标失败:', err);
        alert('获取新坐标失败: ' + err.message);
        btn.classList.remove('loading');
        btn.textContent = '＋';
    }
}

// ====================================================================
// 确定保存
// ====================================================================
async function handleConfirm() {
    if (!currentEditType) return;

    let url, payload;

    if (currentEditType === 'builder') {
        url = '/set_builder_troop_card_pos';
        payload = {
            builder_troop_card_pos: currentPositions.map(p => [p.x, p.y])
        };
    } else if (currentEditType === 'home') {
        url = '/set_home_troop_card_pos';
        payload = {
            home_troop_card_pos: currentPositions.map(p => [p.x, p.y])
        };
        } else {
        // test → /edit_project
        url = '/edit_project';
        payload = {
            [currentTestName]: {
                position: currentPositions.map(p => ({
                    description: p.description,
                    x: p.x,
                    y: p.y,
                    rgb: p.rgb
                }))
            }
        };
    }

    try {
        const res = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);

        closeEditModal();
        await loadData();
    } catch (err) {
        console.error('保存失败:', err);
        alert('保存失败: ' + err.message);
    }
}

// ====================================================================
// 弹窗事件绑定
// ====================================================================
modalClose.addEventListener('click', closeEditModal);
modalCancel.addEventListener('click', closeEditModal);
modalConfirm.addEventListener('click', handleConfirm);
modalOverlay.addEventListener('click', (e) => {
    if (e.target === modalOverlay) closeEditModal();
});
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && modalOverlay.style.display === 'flex') {
        closeEditModal();
    }
});

// ====================================================================
// 启动
// ====================================================================
window.addEventListener('DOMContentLoaded', loadData);