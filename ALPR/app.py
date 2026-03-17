import os
import cv2
import datetime
import time
import urllib.parse
from flask import Flask, request, jsonify, render_template, Response
from werkzeug.utils import secure_filename
from alpr import ALPRSystem

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'static/uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Khởi tạo mô hình ALPR
alpr_system = ALPRSystem(yolo_model_path="best.pt", log_file="alpr_result_log.txt")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload_image', methods=['POST'])
def upload_image():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'})
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'})
    
    if file:
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Đọc ảnh và nhận diện
        frame = cv2.imread(filepath)
        if frame is None:
            return jsonify({'error': 'Invalid image'})
        
        processed_frame, detected_info = alpr_system.detect_and_recognize(frame)
        
        # Lưu ảnh đã được vẽ bounding box
        out_filename = 'processed_' + filename
        out_filepath = os.path.join(app.config['UPLOAD_FOLDER'], out_filename)
        cv2.imwrite(out_filepath, processed_frame)
        
        
        # Ghi log kết quả (cho từng biển số nhận diện)
        image_url = f'/static/uploads/{urllib.parse.quote(out_filename)}'
        for det in detected_info:
            plate = det['plate']
            raw_plate = det.get('raw_plate', plate)
            color = det.get('color', '')
            crop_base64 = det.get('crop_base64', '')
            time_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if plate and len(plate) >= 3 and plate != "Plate" and plate != "Lỗi OCR Engine" and plate != "Lỗi":
                append_log(plate, raw_plate, time_str, image_url, crop_base64, color)
        
        return jsonify({
            'success': True,
            'image_url': image_url,
            'detections': detected_info
        })

def append_log(plate, raw_plate, time_str, image_url="", crop_base64="", color=""):
    log_file_path = "alpr_result_log.txt"
    log_entry = f"Biển số chuẩn hóa: {plate}\n"
    log_entry += f"Biển số gốc: {raw_plate}\n"
    if color:
        log_entry += f"Màu biển: {color}\n"
    log_entry += f"Thời gian: {time_str}\n"
    if image_url:
        log_entry += f"Hình ảnh: {image_url}\n"
    if crop_base64:
        log_entry += f"Crop: {crop_base64}\n"
    log_entry += "--------------------\n"
    
    try:
        with open(log_file_path, "a", encoding="utf-8") as f:
            f.write(log_entry)
    except Exception as e:
        print(f"[ERROR] Could not write to log: {e}")

# Biến lưu vết thời gian ghi nhận biển số trên Webcam (chống spam lưu liên tục)
last_webcam_detection = {}

def gen_frames(camera_id=0):
    camera = cv2.VideoCapture(camera_id)
    while True:
        success, frame = camera.read()
        if not success:
            break
        else:
            processed_frame, detected_info = alpr_system.detect_and_recognize(frame)
            
            # Xử lý tự động chụp ảnh & lưu nếu có biển số xuất hiện
            current_time = time.time()
            for det in detected_info:
                plate = det['plate']
                raw_plate = det.get('raw_plate', plate)
                color = det.get('color', '')
                # Nếu chuỗi trả về hợp lệ
                if plate and len(plate) >= 3 and plate != "Plate" and plate != "Lỗi OCR Engine" and plate != "Lỗi":
                    # Chỉ lưu 1 lần mỗi 5 giây cho cùng 1 biển số để tránh trùng lắp
                    if plate not in last_webcam_detection or (current_time - last_webcam_detection[plate]) > 5:
                        last_webcam_detection[plate] = current_time
                        
                        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
                        
                        # Làm sạch tên file
                        safe_plate = plate.replace('/', '_').replace('\\', '_').replace(':', '_').replace('*', '_').replace('?', '_').replace('"', '_').replace('<', '_').replace('>', '_').replace('|', '_')
                        img_name = f"webcam_cap_{ts}_{safe_plate}.jpg"
                        
                        filepath = os.path.join(app.config['UPLOAD_FOLDER'], img_name)
                        cv2.imwrite(filepath, processed_frame)
                        
                        time_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        img_url = f"/static/uploads/{urllib.parse.quote(img_name)}"
                        append_log(plate, raw_plate, time_str, img_url, det.get('crop_base64', ''), color)

            ret, buffer = cv2.imencode('.jpg', processed_frame)
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(0), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/get_logs', methods=['GET'])
def get_logs():
    logs = []
    log_file_path = "alpr_result_log.txt"
    if os.path.exists(log_file_path):
        try:
            with open(log_file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            current_log = {}
            for line in lines:
                line = line.strip()
                if line.startswith("Biển số chuẩn hóa:"):
                    current_log['plate'] = line.split(":", 1)[1].strip()
                elif line.startswith("Biển số phát hiện:"):
                    current_log['plate'] = line.split(":", 1)[1].strip()
                elif line.startswith("Biển số gốc:"):
                    current_log['raw_plate'] = line.split(":", 1)[1].strip()
                elif line.startswith("Màu biển:"):
                    current_log['color'] = line.split(":", 1)[1].strip()
                elif line.startswith("Thời gian:"):
                    current_log['time'] = line.split(":", 1)[1].strip()
                elif line.startswith("Hình ảnh:"):
                    current_log['image'] = line.split(":", 1)[1].strip()
                elif line.startswith("Crop:"):
                    current_log['crop'] = line.split(":", 1)[1].strip()
                elif line.startswith("--------------------"):
                    if 'plate' in current_log and 'time' in current_log:
                        logs.append(current_log)
                    current_log = {}
        except Exception as e:
            print(f"[ERROR] Could not read log file: {e}")
            
    # Đảo ngược danh sách để hiển thị mới nhất lên đầu
    return jsonify({"logs": list(reversed(logs))})

@app.route('/clear_history', methods=['POST'])
def clear_history():
    # 1. Xoá file log hoặc làm trống nó
    log_file_path = "alpr_result_log.txt"
    if os.path.exists(log_file_path):
        try:
            open(log_file_path, 'w').close()
        except Exception as e:
            print(f"[ERROR] Could not clear log file: {e}")
            
    # 2. Xoá toàn bộ ảnh đã lưu trong thư mục uploads
    upload_folder = app.config['UPLOAD_FOLDER']
    if os.path.exists(upload_folder):
        for filename in os.listdir(upload_folder):
            file_path = os.path.join(upload_folder, filename)
            try:
                if os.path.isfile(file_path):
                    os.remove(file_path)
            except Exception as e:
                print(f"[ERROR] Could not delete file {file_path}: {e}")
                
    return jsonify({"success": True, "message": "Đã dọn dẹp toàn bộ dữ liệu (hình ảnh và chữ) thành công!"})

if __name__ == '__main__':
    print("[INFO] Khởi động Web UI tại http://127.0.0.1:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
