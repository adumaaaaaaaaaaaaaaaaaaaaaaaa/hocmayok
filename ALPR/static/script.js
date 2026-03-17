function switchTab(tabId, event) {
    document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
    
    if (event) {
        event.target.classList.add('active');
    }
    
    document.getElementById(`${tabId}-tab`).classList.add('active');
    
    // Stop webcam if switching away
    if (tabId !== 'webcam') {
        stopWebcam();
    }
    
    if (tabId === 'history') {
        loadHistory();
    }
}

// Drag and drop handling
const dropZone = document.getElementById('drop-zone');

dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
});

dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('dragover');
});

dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
    if (e.dataTransfer.files.length) {
        document.getElementById('file-input').files = e.dataTransfer.files;
        handleFile(e.dataTransfer.files[0]);
    }
});

function handleFile(file) {
    if (!file) return;
    
    const formData = new FormData();
    formData.append('file', file);
    
    dropZone.querySelector('p').innerText = "Đang xử lý ảnh...";
    
    fetch('/upload_image', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        dropZone.style.display = 'none';
        dropZone.querySelector('p').innerText = "Click hoặc kéo thả ảnh vào đây";
        
        const resultsDiv = document.getElementById('image-results');
        resultsDiv.style.display = 'grid';
        
        document.getElementById('result-img').src = data.image_url + "?t=" + new Date().getTime();
        
        const list = document.getElementById('detections-list');
        list.innerHTML = '';
        
        if (data.detections && data.detections.length > 0) {
            data.detections.forEach((det, index) => {
                const li = document.createElement('li');
                li.style.display = "flex";
                li.style.gap = "10px";
                li.style.alignItems = "center";
                
                let cropHtml = det.crop_base64 ? `<img src="data:image/jpeg;base64,${det.crop_base64}" style="height: 40px; border-radius: 4px; border: 1px solid rgba(255,255,255,0.2);">` : '';
                
                li.innerHTML = `
                    <div style="background: rgba(59, 130, 246, 0.2); color: #3b82f6; font-weight: bold; padding: 10px; border-radius: 8px;">#${index + 1}</div>
                    ${cropHtml}
                    <div style="display: flex; flex-direction: column; gap: 4px;">
                        <span class="plate-text">${det.plate}</span>
                        ${det.raw_plate && det.raw_plate !== det.plate ? `<span class="plate-conf" style="color:#94a3b8; font-style: italic;">OCR Gốc: ${det.raw_plate}</span>` : ''}
                        <span class="plate-conf">🎨 Màu biển: <b style="text-transform: capitalize;">${det.color || 'trắng'}</b></span>
                        <span class="plate-conf">Độ phân giải tin cậy: ${(det.confidence * 100).toFixed(1)}%</span>
                        <span class="plate-time">🕒 Thời gian: ${det.time}</span>
                    </div>
                `;
                list.appendChild(li);
            });
        } else {
            list.innerHTML = '<li><span class="plate-text" style="color:#ef4444">Không tìm thấy biển số</span></li>';
        }
        
        // Add reset button
        if (!document.getElementById('reset-btn')) {
            const btn = document.createElement('button');
            btn.id = 'reset-btn';
            btn.innerText = 'Tải Lên Ảnh Khác';
            btn.className = 'tab-btn';
            btn.style.marginTop = '15px';
            btn.style.width = '100%';
            btn.onclick = () => {
                resultsDiv.style.display = 'none';
                dropZone.style.display = 'block';
                document.getElementById('file-input').value = "";
            };
            document.querySelector('.data-panel').appendChild(btn);
        }
    })
    .catch(error => {
        console.error('Error:', error);
        alert("Có lỗi xảy ra trong quá trình xử lý!");
        dropZone.querySelector('p').innerText = "Click hoặc kéo thả ảnh vào đây";
        document.getElementById('file-input').value = "";
    });
}

function startWebcam() {
    const startBtn = document.getElementById('start-webcam');
    const stopBtn = document.getElementById('stop-webcam');
    const wrapper = document.getElementById('video-wrapper');
    const feed = document.getElementById('webcam-feed');
    
    startBtn.style.display = 'none';
    stopBtn.style.display = 'inline-block';
    wrapper.style.display = 'block';
    
    // Set src to the Flask streaming route
    feed.src = "/video_feed?" + new Date().getTime(); // Prevent caching
}

function stopWebcam() {
    const startBtn = document.getElementById('start-webcam');
    const stopBtn = document.getElementById('stop-webcam');
    const wrapper = document.getElementById('video-wrapper');
    const feed = document.getElementById('webcam-feed');
    
    startBtn.style.display = 'inline-block';
    stopBtn.style.display = 'none';
    wrapper.style.display = 'none';
    
    // Stop the video feed request
    feed.src = "";
}

function loadHistory() {
    const list = document.getElementById('history-list');
    list.innerHTML = '<li><span class="plate-time">Đang tải...</span></li>';
    
    fetch('/get_logs')
        .then(res => res.json())
        .then(data => {
            list.innerHTML = '';
            if (data.logs && data.logs.length > 0) {
                data.logs.forEach(log => {
                    const li = document.createElement('li');
                    li.style.display = "flex";
                    li.style.gap = "15px";
                    li.style.alignItems = "center";
                    
                    let cropHtml = log.crop ? `<img src="data:image/jpeg;base64,${log.crop}" style="height: 40px; border-radius: 4px; border: 1px solid rgba(255,255,255,0.2);" title="Ảnh cắt vùng biển số">` : '';
                    let imgHtml = log.image ? `<img src="${log.image}" onerror="this.src=''; this.alt='Không tìm thấy ảnh gốc';" style="width: 120px; height: auto; border-radius: 8px; border: 1px solid rgba(255,255,255,0.1);">` : '<div style="width:120px; height:80px; display:flex; align-items:center; justify-content:center; background:rgba(255,255,255,0.05); border-radius:8px; border:1px dashed rgba(255,255,255,0.2); color: var(--text-secondary); font-size:12px; text-align:center;">Không có ảnh</div>';
                    
                    li.innerHTML = `
                        ${imgHtml}
                        <div style="display: flex; flex-direction: column; gap: 4px; flex: 1;">
                            <div style="display: flex; align-items: center; gap: 10px;">
                                ${cropHtml}
                                <span class="plate-text" style="font-size: 1.4rem;">${log.plate}</span>
                                ${log.raw_plate && log.raw_plate !== log.plate ? `<span style="color:#94a3b8; font-size: 0.85rem; padding-left: 5px;">(Gốc: ${log.raw_plate})</span>` : ''}
                            </div>
                            ${log.color ? `<span class="plate-time">🎨 Màu biển: <b style="text-transform: capitalize; color: #f8fafc;">${log.color}</b></span>` : ''}
                            <span class="plate-time">🕒 Thời gian: ${log.time}</span>
                        </div>
                    `;
                    list.appendChild(li);
                });
            } else {
                list.innerHTML = '<li><span class="plate-time" style="color:#ef4444">Không có nhật ký nhận diện. Hãy tải ảnh lên trước.</span></li>';
            }
        })
        .catch(err => {
            console.error(err);
            list.innerHTML = '<li><span class="plate-time" style="color:#ef4444">Lỗi tải dữ liệu.</span></li>';
        });
}

function clearHistory() {
    if (confirm("⚠️ Bạn có chắc chắn muốn xóa vĩnh viễn toàn bộ lịch sử biển số và hình ảnh đã lưu không? Hành động này rất dứt khoát và sẽ giải phóng dung lượng cho máy tính.")) {
        fetch('/clear_history', {
            method: 'POST'
        })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                alert(data.message);
                loadHistory(); // Tải lại danh sách (giờ sẽ trống trơn)
            } else {
                alert("Có lỗi xảy ra khi dọn dẹp.");
            }
        })
        .catch(err => {
            console.error(err);
            alert("Lỗi kết nối máy chủ máy chủ khi xóa lịch sử.");
        });
    }
}
